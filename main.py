import json
import random

from faker import Faker

import settings
import pandas as pd

from web3 import Web3, HTTPProvider
from web3.middleware import geth_poa_middleware

from utils import load_bin_from_file, colored_print, print_status_bar

GAS_HEX_AS_INT = 3000000

class BlockchainBenchmarkBase:
    def __init__(self, rpc_address):
        self.rpc_address = rpc_address
        self.w3 = None
        self.contract = None
        self.tx_hashes_queue = []
        self.receipts = []

    def connect(self):
        self.w3 = Web3(HTTPProvider(self.rpc_address))
        self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)
        return self

    def cleanup(self):
        self.receipts.clear()
        self.tx_hashes_queue.clear()

    def load_contract(self, contract_address, contract_abi):
        self.contract = self.w3.eth.contract(address=contract_address, abi=contract_abi)
        return self

    def load_account(self, private_key: str):
        return self.w3.eth.account.from_key(private_key)

    def call_contract(self, function_name, args, account):
        # call the contract using raw transaction
        nonce = self.w3.eth.get_transaction_count(account.address, 'pending')
        gas = GAS_HEX_AS_INT  # 1000000
        gas_price = self.w3.to_wei('1', 'gwei')
        contract_function = self.contract.functions[function_name](*args)
        transaction = contract_function.build_transaction({
            'from': account.address,
            'nonce': nonce,
            'gas': gas,
            'gasPrice': gas_price
        })
        signed = account.sign_transaction(transaction)
        try:
            tx_hash = self.w3.eth.send_raw_transaction(signed.rawTransaction)
            return tx_hash
        except Exception as e:
            print(e)
            return None

    def get_transaction_receipt(self, tx_hash):
        return self.w3.eth.wait_for_transaction_receipt(tx_hash)

    def shoot_transaction(self, n, function_name, args, account, unique_args):
        for i in range(n):
            if unique_args:
                tx_hash = self.call_contract(function_name, [args[i]], account)
            else:
                tx_hash = self.call_contract(function_name, args, account)
            self.tx_hashes_queue.append(tx_hash)

        colored_print("Waiting for the transactions to be mined", "blue")
        for tx_hash in self.tx_hashes_queue:
            receipt = self.get_transaction_receipt(tx_hash)
            self.receipts.append(receipt)

    def benchmark_network(self, n_transaction: int, function_name: str, args: list, account):
        # benchmark the network
        colored_print(f"Benchmarking the network ({n_transaction} transactions)", "green")
        self.shoot_transaction(n_transaction, function_name, args, account)
        colored_print("Benchmarking the network done! Se results files", "green")

    def measure_tps(self, n_transaction: int, function_name: str, args: list, account, unique_args=False):
        # measure the tps
        colored_print(f"Measuring the TPS with ({n_transaction} transactions)", "green")

        start_block = self.w3.eth.block_number
        self.shoot_transaction(n_transaction, function_name, args, account, unique_args)
        end_block = self.w3.eth.block_number

        colored_print("Measuring the TPS done! See results files", "blue")
        measured_tps = n_transaction / (end_block - start_block)
        colored_print(f"Measured TPS: {measured_tps}", "green")
        return measured_tps

    def save(self, to_file: str, turn: int = 0):
        if turn == 0:
            with open(to_file, 'w') as f:
                f.write("turn,block_number,block_timestamp,transaction_hash,gas_used,status,contract_address,"
                        "cumulative_gas_used,transaction_index\n")

        blocks_dataframe = pd.read_csv(to_file)
        blocks_data = []
        for receipt in self.receipts:
            blocks_data.append({
                "turn": turn,
                "block_number": receipt["blockNumber"],
                "block_timestamp": self.w3.eth.get_block(receipt["blockNumber"]).timestamp,
                "transaction_hash": receipt["transactionHash"].hex(),
                "gas_used": receipt["gasUsed"],
                "status": receipt["status"],
                "contract_address": self.contract.address,
                "cumulative_gas_used": receipt["cumulativeGasUsed"],
                "transaction_index": receipt["transactionIndex"],
            })

        # append the data to the dataframe
        blocks_dataframe = blocks_dataframe._append(pd.DataFrame(blocks_data))

        blocks_dataframe.to_csv(to_file, index=False)


if __name__ == "__main__":
    faker = Faker()
    TURNS = 30
    TX_PER_TURN = 5000
    benchmark = BlockchainBenchmarkBase(settings.SM_CHAIN_ADDRESS).connect()

    # print network id
    colored_print(f"Network ID: {benchmark.w3.net.version}", "yellow")

    contract_bin = load_bin_from_file(settings.SM_EVALUATION_POINT_ABI_PATH)
    benchmark.load_contract(settings.SM_EVALUATION_POINT_ADDRESS, contract_bin)

    colored_print(f"Loading the account: {settings.SM_CREDENTIALS_PK}", "yellow")
    my_account = benchmark.load_account(settings.SM_CREDENTIALS_PK)
    colored_print(f"Account loaded! \n\t {my_account.address}", "green")

    fake_emails = [faker.email() for _ in range(9000)]
    fake_emails += ["realemail@domain.com" for _ in range(1000)]

    colored_print("evaluateRequest function Starting!", "yellow")
    for i in range(TURNS):
        colored_print(f"Turn {i}", "cyan")
        print_status_bar(i, TURNS-1)
        # randomize the emails list
        random.shuffle(fake_emails)

        benchmark.measure_tps(TX_PER_TURN, "evaluateRequest", fake_emails, my_account, unique_args=True)
        colored_print("Saving the results", "blue")
        benchmark.save("output/results_evaluate_request.csv", turn=i)
        benchmark.cleanup()
    colored_print("evaluateRequest function Done!", "yellow")

    colored_print("**********  New contract test! **********", "green")

    colored_print("saveKeycloakABACEvent function Starting!", "yellow")
    contract_bin = load_bin_from_file(settings.SM_ABAC_EVENTS_ABI_PATH)
    benchmark.load_contract(settings.SM_ABAC_EVENTS_ADDRESS, contract_bin)

    fake_logs = [
        json.dumps(
            {"email": email, "client": "smartClient", "type": "PERMISSION_TOKEN", "username": email.split("@")[0],
             "timestamp": int(faker.date_time_this_year().timestamp())})
        for email in fake_emails
    ]

    for i in range(TURNS):
        colored_print(f"Turn {i}", "cyan")
        print_status_bar(i, TURNS)
        # randomize the emails list
        random.shuffle(fake_emails)

        benchmark.measure_tps(TX_PER_TURN, "saveKeycloakABACEvent", fake_logs, my_account, unique_args=True)
        colored_print("Saving the results", "blue")
        benchmark.save("output/results_abac_logs_request.csv", turn=i)
        benchmark.cleanup()

    colored_print("evaluateRequest function Done!", "yellow")
