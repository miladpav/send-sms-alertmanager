import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import send_sms  # noqa: E402


ALERT_PAYLOAD = {
    'alerts': [
        {
            'status': 'firing',
            'labels': {
                'alertname': 'cpu-Usage-crit',
                'instance': 'node-1',
                'severity': 'critical',
            },
            'startsAt': '2026-01-01T00:00:00.000Z',
            'endsAt': '2026-01-01T00:05:00.000Z',
        }
    ],
    'commonLabels': {
        'team': 'admin',
        'sms_enable': 'true',
    },
    'commonAnnotations': {
        'summary': 'Machine under heavy load',
    },
}

FARAZSMS_PARAMS = {
    'text': 'alert text',
    'recipients': ['09121234567'],
    'line_number': '90008361',
    'number_format': 'english',
}


def _printed_text(mock_print):
    return ' '.join(
        str(call.args[0]) for call in mock_print.call_args_list if call.args
    )


class FarazSMSAPITest(unittest.TestCase):
    def test_sms_send_posts_official_simple_payload(self):
        api = send_sms.FarazSMSAPI('test-api-key')
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'status': 'success',
            'message': '',
            'data': {'id': 1, 'type': 'simple', 'status': 'in-queue'},
        }

        with patch(
            'send_sms.requests.post', return_value=mock_response
        ) as mock_post:
            result = api.sms_send(FARAZSMS_PARAMS)

        mock_post.assert_called_once_with(
            'https://api.farazsms.com/ws/v1/sms/simple',
            headers={
                'Api-Key': 'test-api-key',
                'Content-Type': 'application/json',
                'Accept': 'application/json',
            },
            json=FARAZSMS_PARAMS,
        )
        self.assertEqual(result['status'], 'success')

    def test_sms_send_raises_api_exception_on_error_status(self):
        api = send_sms.FarazSMSAPI('test-api-key')
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.json.return_value = {
            'status': 'error',
            'data': None,
            'message': 'Unauthorized',
        }
        mock_response.text = 'Unauthorized'

        with patch('send_sms.requests.post', return_value=mock_response):
            with self.assertRaises(send_sms.APIException):
                api.sms_send(FARAZSMS_PARAMS)

    def test_sms_send_raises_http_exception_on_request_error(self):
        api = send_sms.FarazSMSAPI('test-api-key')
        error = send_sms.requests.exceptions.ConnectionError('boom')
        with patch('send_sms.requests.post', side_effect=error):
            with self.assertRaises(send_sms.HTTPException):
                api.sms_send(FARAZSMS_PARAMS)


class ProviderSendTest(unittest.TestCase):
    def test_kavenegar_send_sms_uses_api_key_and_receptor(self):
        mock_api = MagicMock()
        mock_api.sms_send.return_value = [{'messageid': 1}]
        with patch.dict(os.environ, {'SMS_API_KEY': 'kavenegar-key'}):
            with patch(
                'send_sms.KavenegarAPI', return_value=mock_api
            ) as mock_cls:
                send_sms.Kavenegar_send_sms('hello', '09121234567')

        mock_cls.assert_called_once_with('kavenegar-key')
        mock_api.sms_send.assert_called_once_with({
            'receptor': '09121234567',
            'message': 'hello',
        })

    def test_kavenegar_send_sms_prints_api_and_http_errors(self):
        mock_api = MagicMock()
        mock_api.sms_send.side_effect = send_sms.APIException('api failed')
        with patch.dict(os.environ, {'SMS_API_KEY': 'kavenegar-key'}):
            with patch('send_sms.KavenegarAPI', return_value=mock_api):
                with patch('builtins.print') as mock_print:
                    send_sms.Kavenegar_send_sms('hello', '09121234567')
        self.assertIn('api failed', _printed_text(mock_print))

        mock_api.sms_send.side_effect = send_sms.HTTPException('http failed')
        with patch.dict(os.environ, {'SMS_API_KEY': 'kavenegar-key'}):
            with patch('send_sms.KavenegarAPI', return_value=mock_api):
                with patch('builtins.print') as mock_print:
                    send_sms.Kavenegar_send_sms('hello', '09121234567')
        self.assertIn('http failed', _printed_text(mock_print))

    def test_farazsms_send_sms_builds_recipients_and_line_number(self):
        mock_api = MagicMock()
        mock_api.sms_send.return_value = {'status': 'success'}
        env = {'SMS_API_KEY': 'faraz-key', 'SMS_LINE_NUMBER': '90008361'}
        with patch.dict(os.environ, env):
            with patch(
                'send_sms.FarazSMSAPI', return_value=mock_api
            ) as mock_cls:
                send_sms.FarazSMS_send_sms(
                    'hello', '09121234567,09120000000'
                )

        mock_cls.assert_called_once_with('faraz-key')
        mock_api.sms_send.assert_called_once_with({
            'text': 'hello',
            'recipients': ['09121234567', '09120000000'],
            'line_number': '90008361',
            'number_format': 'english',
        })

    def test_farazsms_send_sms_prints_api_and_http_errors(self):
        mock_api = MagicMock()
        mock_api.sms_send.side_effect = send_sms.APIException('api failed')
        env = {'SMS_API_KEY': 'faraz-key', 'SMS_LINE_NUMBER': '90008361'}
        with patch.dict(os.environ, env):
            with patch('send_sms.FarazSMSAPI', return_value=mock_api):
                with patch('builtins.print') as mock_print:
                    send_sms.FarazSMS_send_sms('hello', '09121234567')
        self.assertIn('api failed', _printed_text(mock_print))

        mock_api.sms_send.side_effect = send_sms.HTTPException('http failed')
        with patch.dict(os.environ, env):
            with patch('send_sms.FarazSMSAPI', return_value=mock_api):
                with patch('builtins.print') as mock_print:
                    send_sms.FarazSMS_send_sms('hello', '09121234567')
        self.assertIn('http failed', _printed_text(mock_print))

    def test_send_sms_defaults_to_kavenegar(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('SMS_PROVIDER', None)
            with patch('send_sms.Kavenegar_send_sms') as kavenegar_send:
                with patch('send_sms.FarazSMS_send_sms') as faraz_send:
                    send_sms.Send_sms('hello', '09121234567')
        kavenegar_send.assert_called_once_with(
            message='hello', receptor='09121234567'
        )
        faraz_send.assert_not_called()

    def test_send_sms_uses_farazsms_provider(self):
        with patch.dict(os.environ, {'SMS_PROVIDER': 'farazsms'}):
            with patch('send_sms.Kavenegar_send_sms') as kavenegar_send:
                with patch('send_sms.FarazSMS_send_sms') as faraz_send:
                    send_sms.Send_sms('hello', '09121234567')
        faraz_send.assert_called_once_with(
            message='hello', receptor='09121234567'
        )
        kavenegar_send.assert_not_called()


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.client = send_sms.app.test_client()
        self._cwd = os.getcwd()
        os.chdir(ROOT)

    def tearDown(self):
        os.chdir(self._cwd)

    def test_webhook_dispatches_to_selected_provider(self):
        with patch.dict(os.environ, {'SMS_PROVIDER': 'farazsms'}):
            with patch('send_sms.Send_sms') as mock_send:
                response = self.client.post(
                    '/send_sms',
                    data=json.dumps(ALERT_PAYLOAD),
                    content_type='application/json',
                )
        self.assertEqual(response.status_code, 200)
        mock_send.assert_called_once()
        kwargs = mock_send.call_args.kwargs
        self.assertEqual(kwargs['receptor'], '12345678910')
        self.assertIn('cpu-Usage-crit', kwargs['message'])


if __name__ == '__main__':
    unittest.main()
