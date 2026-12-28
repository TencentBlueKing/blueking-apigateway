"""Run with python3 -m unittest discover -s test/l4/external."""

import json
import unittest
from http.client import HTTPConnection
from threading import Thread

from server import create_server


class ItsmFixtureTest(unittest.TestCase):
    def test_approval_tasks_follow_registered_tickets(self):
        with create_server(("127.0.0.1", 0)) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
            client = HTTPConnection(*server.server_address, timeout=3)
            self.addCleanup(client.close)

            def post(path, data):
                client.request(
                    "POST", path, json.dumps(data), {"Content-Type": "application/json"}
                )
                response = client.getresponse()
                return response.status, response.read()

            def register(run_id, tickets):
                return post(
                    "/itsm/fixtures/",
                    {
                        "run_id": run_id,
                        "operator": "l4-second-admin",
                        "tickets": tickets,
                    },
                )[0]

            def lookup(ticket_id):
                return post("/itsm/api/v1/approval_tasks/", {"ticket_id": ticket_id})

            approved = "e2e-" + "a" * 24
            rejected = "e2e-" + "b" * 24
            unknown = "e2e-" + "c" * 24
            first_run = "1" * 20
            second_run = "2" * 20
            self.assertEqual(register(first_run, {approved: "approve"}), 200)
            self.assertEqual(register(second_run, {rejected: "reject"}), 200)
            self.assertEqual(register(second_run, {approved: "approve"}), 400)

            for ticket_id, expected in [(approved, "approve"), (rejected, "reject")]:
                status, response = lookup(ticket_id)
                self.assertEqual(status, 200)
                body = json.loads(response)
                self.assertEqual(body["code"], 0)
                self.assertEqual(
                    body["data"]["items"],
                    [
                        {
                            "status": expected,
                            "operator_type": "user",
                            "operator": "l4-second-admin",
                        }
                    ],
                )

            self.assertEqual(lookup(unknown)[0], 404)
            self.assertEqual(lookup([])[0], 400)
            self.assertEqual(register(first_run, {}), 200)
            self.assertEqual(lookup(approved)[0], 404)
            self.assertEqual(lookup(rejected)[0], 200)
            self.assertEqual(register(second_run, {}), 200)


if __name__ == "__main__":
    unittest.main()
