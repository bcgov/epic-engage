# Copyright © 2019 Province of British Columbia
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
"""Tests for the Submission service.

Test suite to ensure that the Submission service routines are working as expected.
"""
from unittest.mock import patch

import pytest
from sqlalchemy import event

from met_api.constants.comment_status import Status
from met_api.constants.engagement_status import Status as EngagementStatus
from met_api.constants.staff_note_type import StaffNoteType
from met_api.models.comment import Comment
from met_api.models.submission import Submission as SubmissionModel
from met_api.schemas.submission import SubmissionSchema
from met_api.services import authorization
from met_api.services.comment_service import CommentService
from met_api.services.email_verification_service import EmailVerificationService
from met_api.services.submission_service import SubmissionService
from met_api.utils import notification
from tests.utilities.factory_scenarios import TestSurveyInfo
from tests.utilities.factory_utils import (
    factory_comment_model, factory_email_verification, factory_engagement_setting_model, factory_participant_model,
    factory_staff_user_model, factory_submission_model, factory_survey_and_eng_model, set_global_tenant)


def test_create_submission(session):  # pylint:disable=unused-argument
    """Assert that a submission can be Created."""
    survey, eng = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    participant = factory_participant_model()
    factory_engagement_setting_model(eng.id)
    submission_request: SubmissionSchema = {
        'submission_json': '{ "test_question": "test answer"}',
        'survey_id': survey.id,
        'participant_id': participant.id,
        'verification_token': email_verification.verification_token,
    }
    submission = SubmissionService().create(
        email_verification.verification_token, submission_request)
    actual_email_verification = EmailVerificationService().get(
        email_verification.verification_token)

    assert submission is not None
    assert actual_email_verification['is_active'] is False


def test_create_submission_twice_with_same_token(session):  # pylint:disable=unused-argument
    """Assert that a repeat submit with an already-used token is rejected."""
    survey, eng = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    factory_engagement_setting_model(eng.id)
    token = email_verification.verification_token
    survey_id = survey.id
    submission_request: SubmissionSchema = {
        'submission_json': '{ "test_question": "test answer"}',
        'survey_id': survey_id,
        'verification_token': token,
    }
    SubmissionService().create(token, dict(submission_request))

    with pytest.raises(ValueError, match='already verified'):
        SubmissionService().create(token, dict(submission_request))


def test_create_submission_rollback(session):  # pylint:disable=unused-argument
    """Assert that a submission failure will rollback changes to email verification."""
    survey, _ = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    participant = factory_participant_model()

    # Store before rollback
    verification_token = email_verification.verification_token

    submission_request: SubmissionSchema = {
        'submission_json': '{ "test_question": "test answer"}',
        'survey_id': survey.id,
        'participant_id': participant.id,
        'verification_token': verification_token,
    }

    with patch.object(CommentService, 'extract_comments_from_survey', side_effect=ValueError) as mock:
        try:
            SubmissionService().create(verification_token, submission_request)
        except ValueError:
            mock.assert_called()

        # Expire session to get fresh db
        session.expire_all()

        # Fetch from db using saved token
        actual_email_verification = EmailVerificationService().get(verification_token)

        # Submission_id should still be None
        assert actual_email_verification.get('submission_id') is None


def _survey_response(send_report):
    """Set up a survey with a comment question and return a participant's link token and response."""
    set_global_tenant()
    survey, eng = factory_survey_and_eng_model({
        **TestSurveyInfo.survey1,
        'form_json': {'display': 'form', 'components': [{'key': 'simpletextarea', 'inputType': 'text'}]},
    })
    factory_engagement_setting_model(eng.id, send_report=send_report)
    email_verification = factory_email_verification(survey.id)
    email_verification.participant_id = factory_participant_model().id
    email_verification.save()
    return email_verification.verification_token, {
        'submission_json': {'simplepostalcode': 'abc', 'simpletextarea': 'Test Comment'},
        'survey_id': survey.id,
    }


@pytest.mark.parametrize('owner, failing_step', [
    (notification, 'send_email'),
    (SubmissionService, '_render_submission_response_email_template'),
])
def test_create_submission_survives_response_mail_failure(session, owner, failing_step):
    """Assert that the response, its comments and the used link are kept when the response mail fails."""
    token, submission_request = _survey_response(send_report=True)

    with patch.object(owner, failing_step, side_effect=RuntimeError('mail down')) as mock_step:
        submission = SubmissionService().create(token, submission_request)

    mock_step.assert_called_once()
    session.expire_all()
    assert SubmissionModel.find_by_id(submission.id).survey_id == submission_request['survey_id']
    assert [comment.text for comment in Comment.get_by_submission(submission.id)] == ['Test Comment']
    assert EmailVerificationService().get(token)['is_active'] is False


def test_response_mail_is_sent_after_commit_with_short_timeout(session):
    """Assert that the response is committed before its mail goes out, and that the mail waits 10 seconds at most."""
    token, submission_request = _survey_response(send_report=True)
    steps = []
    event.listen(session(), 'after_commit', lambda _: steps.append('commit'))

    with patch.object(notification, 'send_email', autospec=True,
                      side_effect=lambda **kwargs: steps.append(('mail', kwargs.get('timeout')))):
        SubmissionService().create(token, submission_request)

    assert steps == ['commit', ('mail', 10)]


def test_create_submission_sends_no_mail_without_send_report(session):  # pylint:disable=unused-argument
    """Assert that no response mail goes out when the engagement has send_report off."""
    token, submission_request = _survey_response(send_report=False)

    with patch.object(notification, 'send_email') as mock_mail:
        SubmissionService().create(token, submission_request)

    mock_mail.assert_not_called()


def test_review_comment(client, jwt, session, monkeypatch):  # pylint:disable=unused-argument
    """Assert that a comment can be reviewed."""
    with patch.object(authorization, 'check_auth', return_value=True):
        admin_user = factory_staff_user_model(3)
        participant = factory_participant_model()
        survey, eng = factory_survey_and_eng_model()
        submission = factory_submission_model(
            survey.id, eng.id, participant.id)
        factory_comment_model(survey.id, submission.id)
        reasons = {
            'status_id': 2,
        }
        submission_record = SubmissionService().review_comment(
            submission.id, reasons, admin_user.external_id)
        assert submission_record.get('comment_status_id') == 2


def test_review_comment_keeps_is_resubmission_flag(client, jwt, session, monkeypatch):  # pylint:disable=unused-argument
    """Assert that reviewing a resubmitted comment does not clear its is_resubmission flag."""
    with patch.object(authorization, 'check_auth', return_value=True):
        admin_user = factory_staff_user_model(3)
        participant = factory_participant_model()
        survey, eng = factory_survey_and_eng_model()
        submission = factory_submission_model(
            survey.id, eng.id, participant.id)
        factory_comment_model(survey.id, submission.id)

        submission.is_resubmission = True
        submission.save()

        reasons = {
            'status_id': Status.Approved.value,
        }
        submission_record = SubmissionService().review_comment(
            submission.id, reasons, admin_user.external_id)

        assert submission_record.get('comment_status_id') == Status.Approved.value
        assert submission_record.get('is_resubmission') is True


def _reject_with_review_note(engagement_status, note):
    """Reject a comment with a review note and return the mail send_email got."""
    set_global_tenant()
    admin_user = factory_staff_user_model(3)
    participant = factory_participant_model()
    survey, eng = factory_survey_and_eng_model()
    eng.status_id = engagement_status
    eng.save()
    submission = factory_submission_model(survey.id, eng.id, participant.id)
    factory_comment_model(survey.id, submission.id)
    review = {
        'status_id': Status.Rejected.value,
        'has_personal_info': True,
        'staff_note': [{'note': note, 'note_type': StaffNoteType.Review.name}],
    }
    with patch.object(authorization, 'check_auth', return_value=True), \
            patch.object(notification, 'send_email') as mock_mail:
        SubmissionService().review_comment(submission.id, review, admin_user.external_id)
    return mock_mail.call_args.kwargs


@pytest.mark.parametrize('engagement_status', [EngagementStatus.Published.value, EngagementStatus.Closed.value])
def test_rejected_mail_body_shows_review_note(session, engagement_status):  # pylint:disable=unused-argument
    """Assert that the fallback rejection mail shows the staff review note."""
    mail = _reject_with_review_note(engagement_status, 'Please remove the phone number.')

    assert 'Please remove the phone number.' in mail['html_body']


@pytest.mark.parametrize('engagement_status', [EngagementStatus.Published.value, EngagementStatus.Closed.value])
def test_rejected_mail_body_signs_with_team_name(session, engagement_status):  # pylint:disable=unused-argument
    """Assert that the fallback rejection mail is signed with the tenant's team name."""
    mail = _reject_with_review_note(engagement_status, 'note')

    assert mail['args']['tenant_name']
    assert f"<p>The {mail['args']['tenant_name']} Team</p>" in mail['html_body']


def test_rejected_mail_body_links_to_edit_page(session):  # pylint:disable=unused-argument
    """Assert that the fallback rejection mail links to the page where the comment can be edited."""
    mail = _reject_with_review_note(EngagementStatus.Published.value, 'note')

    assert mail['args']['submission_url']
    assert f"href='{mail['args']['submission_url']}'" in mail['html_body']


def test_auto_approval_of_submissions_without_comment(session):  # pylint:disable=unused-argument
    """Assert that a submission without comment is auto approved."""
    survey, eng = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    participant = factory_participant_model()
    factory_engagement_setting_model(eng.id)
    submission_request: SubmissionSchema = {
        'submission_json': {'simplepostalcode': 'abc', 'simpletextarea': '', 'simpletextarea1': ''},
        'survey_id': survey.id,
        'participant_id': participant.id,
        'verification_token': email_verification.verification_token,
    }
    submission = SubmissionService().create(
        email_verification.verification_token, submission_request)

    assert submission is not None
    assert submission.comment_status_id == Status.Approved.value


def test_submissions_with_comment_are_not_auto_approved(session):  # pylint:disable=unused-argument
    """Assert that a submission with comment is not auto approved."""
    survey, eng = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    participant = factory_participant_model()
    factory_engagement_setting_model(eng.id)
    submission_request: SubmissionSchema = {
        'submission_json': {'simplepostalcode': 'abc', 'simpletextarea': 'Test Comment',
                            'simpletextarea1': 'Test Comment 2'},
        'survey_id': survey.id,
        'participant_id': participant.id,
        'verification_token': email_verification.verification_token,
    }
    submission = SubmissionService().create(
        email_verification.verification_token, submission_request)

    assert submission is not None
    assert submission.comment_status_id == Status.Pending.value


def test_check_if_submission_can_handle_multiple_comments(session):
    """Assert that submissions can handle multiple comments."""
    survey, eng = factory_survey_and_eng_model()
    email_verification = factory_email_verification(survey.id)
    participant = factory_participant_model()
    factory_engagement_setting_model(eng.id)
    # Create a sample submission with a comment in a text field that starts with 'simpletextarea'
    submission_request: SubmissionSchema = {
        'submission_json': {'simplepostalcode': 'abc', 'simpletextfield': 'This is some text',
                            'simpletextfield2': 'This is some text 2', 'simpletextarea2': 'This is a comment 1',
                            'simpletextarea1': 'This is a comment 1'},
        'survey_id': survey.id,
        'participant_id': participant.id,
        'verification_token': email_verification.verification_token,
    }

    submission = SubmissionService().create(
        email_verification.verification_token, submission_request)
    submission_json = submission.submission_json

    # Assert that the function returns True since there is a comment in a text field that starts with 'simpletextfield2'
    assert 'simpletextfield2' in submission_json.keys()
