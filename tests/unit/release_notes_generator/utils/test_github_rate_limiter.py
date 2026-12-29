#
# Copyright 2023 ABSA Group Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

from datetime import datetime, timedelta

from github import GithubException
from requests.exceptions import ConnectionError as RequestsConnectionError

from release_notes_generator.utils.decorators import safe_call_decorator
from release_notes_generator.utils.github_rate_limiter import GithubRateLimiter


def test_rate_limiter_extended_sleep_remaining_1(mocker, rate_limiter, mock_rate_limiter):
    # Patch time.sleep to avoid actual delay and track call count
    mock_sleep = mocker.patch("time.sleep", return_value=None)
    mock_rate_limiter.rate.remaining = 1

    # Mock method to be wrapped
    method_mock = mocker.Mock()
    wrapped_method = rate_limiter(method_mock)

    wrapped_method()

    method_mock.assert_called_once()
    mock_sleep.assert_called_once()


def test_rate_limiter_extended_sleep_remaining_10(mocker, rate_limiter):
    # Patch time.sleep to avoid actual delay and track call count
    mock_sleep = mocker.patch("time.sleep", return_value=None)

    # Mock method to be wrapped
    method_mock = mocker.Mock()
    wrapped_method = rate_limiter(method_mock)

    wrapped_method()

    method_mock.assert_called_once()
    mock_sleep.assert_not_called()


def test_rate_limiter_extended_sleep_remaining_1_negative_reset_time(mocker, rate_limiter, mock_rate_limiter):
    # Patch time.sleep to avoid actual delay and track call count
    mock_sleep = mocker.patch("time.sleep", return_value=None)
    mock_rate_limiter.rate.remaining = 1
    mock_rate_limiter.rate.reset = datetime.now() + timedelta(hours=1)

    # Mock method to be wrapped
    method_mock = mocker.Mock()
    wrapped_method = rate_limiter(method_mock)

    wrapped_method()

    method_mock.assert_called_once()
    mock_sleep.assert_called_once()


def test_rate_limiter_proceeds_on_github_api_error(mocker):
    mock_github_client = mocker.Mock()
    mock_github_client.get_rate_limit.side_effect = GithubException(503, {}, {})
    mock_log_warning = mocker.patch("release_notes_generator.utils.github_rate_limiter.logger.warning")
    mock_sleep = mocker.patch("time.sleep", return_value=None)

    method_mock = mocker.Mock(return_value="ok")
    method_mock.__name__ = "sample_call"
    wrapped = safe_call_decorator(GithubRateLimiter(mock_github_client))(method_mock)

    result = wrapped("arg1", key="val")

    assert result == "ok"
    method_mock.assert_called_once_with("arg1", key="val")
    mock_log_warning.assert_called_once()
    mock_sleep.assert_not_called()


def test_rate_limiter_proceeds_on_network_error(mocker):
    mock_github_client = mocker.Mock()
    mock_github_client.get_rate_limit.side_effect = RequestsConnectionError("connection reset")
    mock_log_warning = mocker.patch("release_notes_generator.utils.github_rate_limiter.logger.warning")
    mock_sleep = mocker.patch("time.sleep", return_value=None)

    method_mock = mocker.Mock(return_value=42)
    wrapped = GithubRateLimiter(mock_github_client)(method_mock)

    result = wrapped()

    assert result == 42
    method_mock.assert_called_once_with()
    mock_log_warning.assert_called_once()
    mock_sleep.assert_not_called()
