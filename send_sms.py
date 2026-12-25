import json as JSON
from flask import Flask, request
from gevent.pywsgi import WSGIServer
from kavenegar import APIException, HTTPException, KavenegarAPI
import os
import re
import requests
import socket
import yaml

__author__ = "Milad PourAllahverdi"
########################################################################


app = Flask(__name__)

FARAZSMS_BASE_URL = 'https://api.farazsms.com'
FARAZSMS_SIMPLE_SEND_PATH = '/ws/v1/sms/simple'
MISSING_API_KEY = (
    ' !!!!!!  You should define SMS_API_KEY="API_KEY" '
    'environment in your os  !!!!!!!!!!'
)
MISSING_LINE_NUMBER = (
    ' !!!!!!  You should define SMS_LINE_NUMBER="LINE_NUMBER" '
    'environment in your os  !!!!!!!!!!'
)


class FarazSMSAPI(object):
    def __init__(self, apikey):
        self.apikey = apikey
        self.headers = {
            'Api-Key': self.apikey,
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }

    def sms_send(self, params=None):
        url = FARAZSMS_BASE_URL + FARAZSMS_SIMPLE_SEND_PATH
        try:
            http_response = requests.post(
                url, headers=self.headers, json=params
            )
            try:
                response = http_response.json()
            except ValueError as e:
                raise HTTPException(e)
            if http_response.status_code != 200:
                if isinstance(response, dict):
                    message = response.get('message')
                else:
                    message = http_response.text
                raise APIException(
                    u'APIException[%s] %s' % (
                        http_response.status_code, message
                    )
                )
            api_status = response.get('status') if isinstance(
                response, dict
            ) else None
            if api_status == 'error':
                raise APIException(
                    u'APIException[%s] %s' % (
                        response.get('status'), response.get('message')
                    )
                )
            return response
        except requests.exceptions.RequestException as e:
            raise HTTPException(e)


def Contacts_Creator(response):
    if 'team' in response['commonLabels']:
        team = response['commonLabels']['team']
    else:
        team = 'admin'
    receptor = ''
    with open("./contacts.yml", 'r') as contact_info:
        out = yaml.load(contact_info, Loader=yaml.FullLoader)

    temp_contact_list = []
    for key, val in out.items():
        team_name = key
        key = [list(ph.values()) for ph in val]
        if team == str(team_name):
            receptor = re.sub(
                "[\\[-\\]]", "", ','.join(str(e) for e in key)
            )
            break
        if team == 'all' or 'ALL' or 'All':
            temp_contact_list = temp_contact_list + key
            receptor = re.sub(
                "[\\[-\\]]", "",
                ','.join(str(e) for e in temp_contact_list)
            )

    receptor = re.sub("\\'", "", receptor)
    # print("receptor : ", receptor)
    return receptor


def Message_Creator(response):
    status = response['alerts'][0]['status']
    labels = response['alerts'][0]['labels']
    init_time = response['alerts'][0]['startsAt'].replace("T", " ")
    init_time = re.sub("\\..*", "", init_time)
    severity = labels['severity']
    alertname = labels['alertname']
    instance = labels['instance']
    summary = response['commonAnnotations']['summary']

    if status == "resolved":
        severity = "ok"
        init_time = response['alerts'][0]['endsAt'].replace("T", " ")
        init_time = re.sub("\\..*", "", init_time)

    message = (
            alertname +
            "\n----------------------------\n" +
            status.upper() + " -- " + instance + "\n" +
            "***  ! " + severity.upper() + " !  ***\n" +
            init_time + "\n" +
            summary
    )
    # print("message: \n", message)
    return message


def _sms_recipients(receptor):
    return [item.strip() for item in str(receptor).split(',') if item.strip()]


def Kavenegar_send_sms(message, receptor):
    key = 'SMS_API_KEY'
    sms_api = os.getenv(key, MISSING_API_KEY)
    print(sms_api)
    try:
        api = KavenegarAPI(sms_api)
        params = {
            'receptor': receptor,
            'message': message,
        }
        response = api.sms_send(params)
        print(str(response))
    except APIException as e:
        print(e)
    except HTTPException as e:
        print(e)


def FarazSMS_send_sms(message, receptor):
    key = 'SMS_API_KEY'
    sms_api = os.getenv(key, MISSING_API_KEY)
    print(sms_api)
    line_number = os.getenv('SMS_LINE_NUMBER', MISSING_LINE_NUMBER)
    print(line_number)
    try:
        api = FarazSMSAPI(sms_api)
        params = {
            'text': message,
            'recipients': _sms_recipients(receptor),
            'line_number': line_number,
            'number_format': 'english',
        }
        response = api.sms_send(params)
        print(str(response))
    except APIException as e:
        print(e)
    except HTTPException as e:
        print(e)


def Send_sms(message, receptor):
    provider = os.getenv('SMS_PROVIDER', 'kavenegar').strip().lower()
    if provider == 'farazsms':
        FarazSMS_send_sms(message=message, receptor=receptor)
    else:
        Kavenegar_send_sms(message=message, receptor=receptor)


@app.route('/send_sms', methods=['POST'])
def webhook():
    prometheus_data = JSON.loads(request.data)
    prometheus_data_pretty = JSON.dumps(prometheus_data, indent=2)
    print("\n", prometheus_data_pretty, "\n")
    print(
        "\n########################################"
        "########################################\n"
    )
    receptor = Contacts_Creator(prometheus_data)
    message = Message_Creator(prometheus_data)
    print("Receptor: ", receptor)
    print("Message: \n", message)
    sms_enable = prometheus_data['commonLabels'].get('sms_enable')
    if (
        'sms_enable' in prometheus_data['commonLabels']
        and sms_enable == 'true' or 'TRUE' or 'True'
    ):
        Send_sms(message=message, receptor=receptor)
    else:
        pass
    return prometheus_data


if __name__ == '__main__':
    hostname = socket.gethostname()
    IP = socket.gethostbyname(hostname)
    PORT = 5000
    print("Webhook is available on http://{0}:{1}/send_sms\n".format(IP, PORT))
    WSGIServer(('0.0.0.0', PORT), app).serve_forever()
