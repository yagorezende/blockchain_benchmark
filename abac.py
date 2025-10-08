import json
import random
import time
from threading import Thread
from typing import List

import pandas as pd
import requests
from faker import Faker

import settings
from utils import colored_print, print_status_bar


class ABACBenchmark:
    def __init__(self, keycloak_token_url: str = None, keycloak_client_id: str = None,
                 keycloak_client_secret: str = None):
        self.keycloak_url = keycloak_token_url
        self.keycloak_client_id = keycloak_client_id
        self.keycloak_client_secret = keycloak_client_secret
        self.requests = []

    def login(self, username: str, password: str) -> dict:
        request_data = {
            'client_id': self.keycloak_client_id,
            'client_secret': self.keycloak_client_secret,
            'username': username,
            'password': password,
            'grant_type': 'password',
            'scope': 'openid email profile'
        }

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
        }

        response = requests.post(self.keycloak_url, data=request_data, headers=headers)
        token = response.json()
        token['username'] = username
        token['password'] = password
        return token

    def refresh_token(self, token: dict) -> dict:
        request_data = {
            'client_id': self.keycloak_client_id,
            'client_secret': self.keycloak_client_secret,
            'refresh_token': token['refresh_token'],
            'grant_type': 'refresh_token',
            'scope': 'openid'
        }

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
        }

        response = requests.post(self.keycloak_url, data=request_data, headers=headers)
        new_token = response.json()
        new_token['username'] = token['username']
        new_token['password'] = token['password']
        return new_token

    def cleanup(self):
        self.requests.clear()

    def shoot_requests_with_threads(self, n: int, tokens: List[dict], endpoint: str, _random=False, _threads=1):
        """
        This method run the shoot_requests method in separated threads
        :param n: number of requests (each thread holds n/_threads requests)
        :param tokens: accounts OAuth tokens
        :param endpoint: request URL
        :param _random: random token selection
        :param _threads: number of threads
        :return: None
        """

        colored_print(f"Running {n} requests with {_threads} threads", "yellow")
        threads = []
        for i in range(_threads):
            colored_print(f"Thread {i} started", "cyan")
            threads.append(Thread(target=self.shoot_requests, args=(n // _threads, tokens, endpoint, _random)))
            threads[i].start()

        for i in range(_threads):
            colored_print(f"\t* Thread {i} joined", "cyan")
            threads[i].join()
            colored_print(f"\t* Thread {i} finished", "cyan")

    def shoot_requests(self, n: int, tokens: List[dict], endpoint: str, _random=False, method: str ='GET', body: dict=None):
        cumulative_time = 0
        for _ in range(n):
            token_index = random.randint(0, len(tokens) - 1) if _random else 0
            headers = {
                'Authorization': f'Bearer {tokens[token_index]["access_token"]}'
            }
            start = time.time()
            response = requests.request(method, endpoint, headers=headers, json=body)
            end = time.time()

            if response.status_code == 401:
                colored_print("Token expired, refreshing token", "red")
                tokens[token_index] = self.login(tokens[token_index]['username'], tokens[token_index]['password'])
                headers = {
                    'Authorization': f'Bearer {tokens[token_index]["access_token"]}'
                }
                start = time.time()
                response = requests.get(endpoint, headers=headers)
                end = time.time()

            cumulative_time += end - start
            self.requests.append({
                'request_time': end - start,
                'status_code': response.status_code,
                'endpoint': endpoint,
                'response': json.dumps(response.json())
            })
            tokens[token_index] = self.refresh_token(tokens[token_index])
        measured_mean = cumulative_time / n
        colored_print(f"Measured Mean TTR: {measured_mean:.2f}s", "green")

    def save(self, file_path: str, turn: int = 0):
        if turn == 1:
            with open(file_path, 'w') as f:
                f.write("turn,request_time,status_code,endpoint,response\n")

        data_frame = pd.read_csv(file_path)
        data = []
        for request in self.requests:
            data.append({
                'turn': turn,
                'request_time': request['request_time'],
                'status_code': request['status_code'],
                'endpoint': request['endpoint'],
                'response': request['response']
            })

        data_frame = data_frame._append(pd.DataFrame(data))
        data_frame.to_csv(file_path, index=False)


if __name__ == '__main__':
    TURNS = 1
    CLIENT_ID = settings.SM_ACCESS_TOKEN_CLIENT_ID
    CLIENT_SECRET = settings.SM_ACCESS_TOKEN_CLIENT_SECRET
    TOKEN_URL = settings.SM_ACCESS_TOKEN_URL
    abac_benchmark = ABACBenchmark(TOKEN_URL, CLIENT_ID, CLIENT_SECRET)

    request_body = {
        "uri": "/testing",
        "origin_ip": "172.21.0.1",
        "scope": "read:data"
    }

    accounts_token = [
        abac_benchmark.login('yagorezende', '*********'),
        abac_benchmark.login('yagorezende2', '*********'),
        abac_benchmark.login('yagorezende3', '*********'),
        abac_benchmark.login('yagorezende4', '*********'),
        abac_benchmark.login('yagorezende5', '*********'),
        abac_benchmark.login('yagorezende6', '*********'),
    ]

    colored_print("evaluateRequest function Starting!", "yellow")
    for i in range(1, TURNS+1):
        colored_print(f"Turn {i}", "cyan")
        print_status_bar(i, TURNS - 2)
        # randomize the emails list

        abac_benchmark.shoot_requests(25, accounts_token, settings.SM_EVALUATE_REQUEST_ENDPOINT,
                                      _random=True, method='POST', body=request_body)
        colored_print("Saving the results", "blue")
        abac_benchmark.save("output/extreme_xp.csv", turn=i)
        abac_benchmark.cleanup()
    colored_print("evaluateRequest function Done!", "yellow")
