import hashlib
import hmac
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import parse_qs, urlparse

import requests

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BANK_REPO_DIR = os.path.abspath(os.path.join(REPO_DIR, "..", "DEKONT-KAWEB"))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

import subscription_engine


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_http(url, timeout=15):
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            r = requests.get(url, timeout=1.5)
            if r.status_code < 500:
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.2)
    raise RuntimeError(f"Server did not become ready at {url}: {last_err}")


class SubscriptionWebhookUnitTests(unittest.TestCase):
    def test_hmac_verification_with_and_without_timestamp(self):
        secret = "whsec_unit_test_secret"
        raw = b'{"event_id":"evt_1","event":"payment.succeeded","username":"alice","plan_id":"pro"}'
        ts = str(int(time.time()))

        sig_ts = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
        self.assertTrue(subscription_engine.verify_webhook_signature(raw, f"sha256={sig_ts}", ts, secret))
        self.assertFalse(subscription_engine.verify_webhook_signature(raw, f"sha256={sig_ts}", str(int(time.time()) - 900), secret))
        self.assertFalse(subscription_engine.verify_webhook_signature(raw + b" ", f"sha256={sig_ts}", ts, secret))

        sig_raw = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        self.assertTrue(subscription_engine.verify_webhook_signature(raw, sig_raw, "", secret))
        self.assertFalse(subscription_engine.verify_webhook_signature(raw, "sha256=deadbeef", "", secret))

    def test_webhook_event_lifecycle_and_idempotency(self):
        db = {
            "settings": {
                "bank_webhook_secret": "whsec_test_123",
                "bank_api_key": "bk_live_test_123",
                "bank_site_url": "http://localhost:5001",
                "bank_checkout_path": "/checkout",
            },
            "users": {
                "alice": {"username": "alice", "role": "user", "credits": 0}
            },
        }
        subscription_engine.ensure_plans_and_bank_settings(db)
        subscription_engine.ensure_user_subscription(db["users"]["alice"], db)

        intent, err = subscription_engine.create_checkout_intent(db, "alice", "pro", return_url="http://localhost:5000/")
        self.assertIsNone(err)
        self.assertIn("session_id=", intent["checkout_url"])

        # Failed payment keeps plan as free
        ok_fail, res_fail = subscription_engine.process_bank_webhook_event(db, {
            "event_id": "evt_fail_1",
            "event": "payment.failed",
            "session_id": intent["session_id"],
            "username": "alice",
            "reason": "Yetersiz bakiye",
        })
        self.assertTrue(ok_fail)
        self.assertEqual(res_fail["session_status"], "failed")
        self.assertEqual(db["users"]["alice"]["subscription"]["plan_id"], "free")

        # Succeeded payment upgrades plan to pro
        ok_succ, res_succ = subscription_engine.process_bank_webhook_event(db, {
            "event_id": "evt_ok_1",
            "event": "payment.succeeded",
            "session_id": intent["session_id"],
            "username": "alice",
            "plan_id": "pro",
        })
        self.assertTrue(ok_succ)
        self.assertEqual(res_succ["plan_id"], "pro")
        self.assertEqual(db["users"]["alice"]["subscription"]["plan_id"], "pro")
        self.assertEqual(db["billing_sessions"][intent["session_id"]]["status"], "completed")

        # Duplicate event_id is idempotent
        ok_dup, res_dup = subscription_engine.process_bank_webhook_event(db, {
            "event_id": "evt_ok_1",
            "event": "payment.succeeded",
            "session_id": intent["session_id"],
            "username": "alice",
            "plan_id": "pro",
        })
        self.assertTrue(ok_dup)
        self.assertTrue(res_dup["idempotent"])


@unittest.skipUnless(os.path.isdir(BANK_REPO_DIR), "Sibling DEKONT-KAWEB repo not found")
class CrossRepoEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.aethel_db_path = os.path.join(cls.tmpdir.name, "aethel_db.json")
        cls.bank_db_path = os.path.join(cls.tmpdir.name, "bank_db.json")

        cls.aethel_port = _free_port()
        cls.bank_port = _free_port()
        cls.aethel_url = f"http://127.0.0.1:{cls.aethel_port}"
        cls.bank_url = f"http://127.0.0.1:{cls.bank_port}"
        cls.shared_secret = "whsec_e2e_shared_hmac_secret_2026"
        cls.shared_api_key = "bk_live_e2e_shared_api_key_2026"

        # Seed Aethel DB with authorized device & test users
        import security_utils
        cls.device_id = "dev_e2e_test_001"
        aethel_seed = {
            "settings": {
                "bank_site_url": cls.bank_url,
                "bank_checkout_path": "/checkout",
                "bank_webhook_secret": cls.shared_secret,
                "bank_api_key": cls.shared_api_key,
            },
            "authorized_devices": {
                cls.device_id: {"device_id": cls.device_id, "label": "e2e-test"}
            },
            "users": {
                "e2e_user": {
                    "username": "e2e_user",
                    "password_hash": security_utils.hash_secret("pass1234"),
                    "role": "user",
                    "credits": 0,
                    "allowed_models": ["*"],
                },
                "e2e_user2": {
                    "username": "e2e_user2",
                    "password_hash": security_utils.hash_secret("pass1234"),
                    "role": "user",
                    "credits": 0,
                    "allowed_models": ["*"],
                },
            },
        }
        with open(cls.aethel_db_path, "w", encoding="utf-8") as f:
            json.dump(aethel_seed, f)

        aethel_env = os.environ.copy()
        aethel_env.update({
            "PORT": str(cls.aethel_port),
            "FLASK_DEBUG": "0",
            "AETHEL_DB_FILE": cls.aethel_db_path,
            "BANK_SITE_URL": cls.bank_url,
            "BANK_CHECKOUT_PATH": "/checkout",
            "BANK_WEBHOOK_SECRET": cls.shared_secret,
            "BANK_API_KEY": cls.shared_api_key,
            "DATABASE_URL": "",
        })
        cls.aethel_proc = subprocess.Popen(
            [sys.executable, "app.py"],
            cwd=REPO_DIR,
            env=aethel_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        bank_env = os.environ.copy()
        bank_env.update({
            "PORT": str(cls.bank_port),
            "DB_FILE": cls.bank_db_path,
            "COOKIE_SECURE": "0",
            "ADMIN_PASSWORD": "bank_admin_pw",
            "AETHEL_SITE_URL": cls.aethel_url,
            "AETHEL_WEBHOOK_URL": f"{cls.aethel_url}/api/billing/bank/webhook",
            "AETHEL_VERIFY_INTENT_URL": f"{cls.aethel_url}/api/billing/bank/verify-intent",
            "AETHEL_WEBHOOK_SECRET": cls.shared_secret,
            "AETHEL_BANK_API_KEY": cls.shared_api_key,
            "MONGO_URI": "",
        })
        cls.bank_proc = subprocess.Popen(
            [sys.executable, "app.py"],
            cwd=BANK_REPO_DIR,
            env=bank_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        _wait_http(f"{cls.aethel_url}/api/billing/plans", timeout=20)
        _wait_http(f"{cls.bank_url}/api/session", timeout=20)

        # Register, verify & fund two Dekontika Bank users (one without 3D, one with 3D)
        cls.bank_admin_sess = requests.Session()
        s_r = cls.bank_admin_sess.get(f"{cls.bank_url}/api/session", timeout=5)
        adm_csrf = s_r.json()["csrf"]
        login_adm = cls.bank_admin_sess.post(
            f"{cls.bank_url}/api/login",
            json={"email": "admin", "password": "bank_admin_pw"},
            headers={"X-CSRF-Token": adm_csrf},
            timeout=5,
        )
        assert login_adm.status_code == 200
        adm_csrf = login_adm.json()["csrf"]

        for email, pw, bal, disable_3d in [
            ("buyer@dekontika.test", "buyer123", 2000.0, True),
            ("buyer3d@dekontika.test", "buyer123", 2000.0, False),
        ]:
            us = requests.Session()
            csrf = us.get(f"{cls.bank_url}/api/session", timeout=5).json()["csrf"]
            reg = us.post(
                f"{cls.bank_url}/api/register",
                json={"email": email, "password": pw, "ad_soyad": email.split("@")[0]},
                headers={"X-CSRF-Token": csrf},
                timeout=5,
            )
            assert reg.status_code == 200
            csrf = reg.json()["csrf"]
            if disable_3d:
                t3 = us.post(f"{cls.bank_url}/api/user/toggle-3d", json={}, headers={"X-CSRF-Token": csrf}, timeout=5)
                assert t3.status_code == 200

            cls.bank_admin_sess.post(
                f"{cls.bank_url}/api/admin/direct-verify",
                json={"email": email},
                headers={"X-CSRF-Token": adm_csrf},
                timeout=5,
            )
            cls.bank_admin_sess.post(
                f"{cls.bank_url}/api/admin/edit-user",
                json={"email": email, "action": "bakiye_ekle", "amount": bal},
                headers={"X-CSRF-Token": adm_csrf},
                timeout=5,
            )

    @classmethod
    def tearDownClass(cls):
        for p in (getattr(cls, "aethel_proc", None), getattr(cls, "bank_proc", None)):
            if p is not None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
        cls.tmpdir.cleanup()

    def _login_aethel(self, username):
        sess = requests.Session()
        r = sess.post(
            f"{self.aethel_url}/api/auth/login",
            json={"username": username, "password": "pass1234", "device_id": self.device_id},
            timeout=5,
        )
        self.assertEqual(r.status_code, 200, r.text)
        return sess

    def _login_bank(self, email):
        sess = requests.Session()
        csrf = sess.get(f"{self.bank_url}/api/session", timeout=5).json()["csrf"]
        r = sess.post(
            f"{self.bank_url}/api/login",
            json={"email": email, "password": "buyer123"},
            headers={"X-CSRF-Token": csrf},
            timeout=5,
        )
        self.assertEqual(r.status_code, 200, r.text)
        return sess, r.json()["csrf"]

    def test_e2e_checkout_balance_webhook_and_activation(self):
        aethel_sess = self._login_aethel("e2e_user")

        # 1) User starts on Free plan
        st0 = aethel_sess.get(f"{self.aethel_url}/api/billing/status", timeout=5).json()
        self.assertEqual(st0["quota"]["plan_id"], "free")
        self.assertTrue(st0["bank_configured"])

        # 2) Create checkout intent for Aethel Pro (499 TRY)
        ci_r = aethel_sess.post(
            f"{self.aethel_url}/api/billing/checkout-intent",
            json={"plan_id": "pro", "return_url": f"{self.aethel_url}/"},
            timeout=5,
        )
        self.assertEqual(ci_r.status_code, 200, ci_r.text)
        intent = ci_r.json()["intent"]
        checkout_url = intent["checkout_url"]
        self.assertTrue(checkout_url.startswith(f"{self.bank_url}/checkout?"))

        # 3) Load Dekontika /checkout page & initialize verified session
        bank_sess, bank_csrf = self._login_bank("buyer@dekontika.test")
        page_r = bank_sess.get(checkout_url, timeout=5)
        self.assertEqual(page_r.status_code, 200)
        self.assertIn("DEKONTİKA", page_r.text)

        qs = {k: v[0] for k, v in parse_qs(urlparse(checkout_url).query).items()}
        init_r = bank_sess.post(
            f"{self.bank_url}/api/aethel/checkout/init",
            json=qs,
            headers={"X-CSRF-Token": bank_csrf},
            timeout=5,
        )
        self.assertEqual(init_r.status_code, 200, init_r.text)
        init_data = init_r.json()
        self.assertEqual(init_data["checkout"]["verified_via"], "verify_intent_api")
        self.assertEqual(init_data["checkout"]["amount"], 499.0)

        # 4) Pay via Dekontika balance -> triggers HMAC-SHA256 webhook to Aethel
        pay_r = bank_sess.post(
            f"{self.bank_url}/api/aethel/checkout/pay",
            json={"session_id": intent["session_id"], "method": "balance"},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=10,
        )
        self.assertEqual(pay_r.status_code, 200, pay_r.text)
        pay_data = pay_r.json()
        self.assertTrue(pay_data["webhook_delivered"])
        self.assertEqual(pay_data["webhook_http_code"], 200)
        self.assertEqual(pay_data["checkout"]["status"], "completed")
        self.assertIn("checkout_status=success", pay_data["checkout"]["redirect_url"])

        # 5) Verify Dekontika balance was deducted (2000 - 499 = 1501)
        udata = bank_sess.get(f"{self.bank_url}/api/user-data", timeout=5).json()
        self.assertAlmostEqual(udata["user"]["bakiye"], 1501.0, places=2)

        # 6) Verify Aethel activated the Pro subscription
        cs_r = aethel_sess.get(f"{self.aethel_url}/api/billing/checkout-status/{intent['session_id']}", timeout=5).json()
        self.assertEqual(cs_r["status"], "completed")
        self.assertEqual(cs_r["quota"]["plan_id"], "pro")
        self.assertEqual(cs_r["quota"]["max_reasoning_level"], 6)
        self.assertTrue(cs_r["quota"]["features"]["video_studio"])

    def test_e2e_3d_card_approval_rejection_cancel_and_security(self):
        aethel_sess = self._login_aethel("e2e_user2")
        bank_sess, bank_csrf = self._login_bank("buyer3d@dekontika.test")
        card = bank_sess.get(f"{self.bank_url}/api/user-data", timeout=5).json()["user"]

        # 1) 3D Secure Card Rejection -> Aethel stays Free and session becomes failed
        ci_fail = aethel_sess.post(
            f"{self.aethel_url}/api/billing/checkout-intent",
            json={"plan_id": "plus", "return_url": f"{self.aethel_url}/"},
            timeout=5,
        ).json()["intent"]
        qs_fail = {k: v[0] for k, v in parse_qs(urlparse(ci_fail["checkout_url"]).query).items()}
        bank_sess.post(f"{self.bank_url}/api/aethel/checkout/init", json=qs_fail, headers={"X-CSRF-Token": bank_csrf}, timeout=5)
        pay_3d = bank_sess.post(
            f"{self.bank_url}/api/aethel/checkout/pay",
            json={"session_id": ci_fail["session_id"], "method": "card", "kart_no": card["kart_no"], "skt": card["skt"], "cvv": card["cvv"]},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=5,
        ).json()
        self.assertEqual(pay_3d["status"], "3d_pending")
        onay_id = pay_3d["checkout"]["onay_id"]

        dec_red = bank_sess.post(
            f"{self.bank_url}/api/card/decision-3d",
            json={"onay_id": onay_id, "karar": "red"},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=10,
        )
        self.assertEqual(dec_red.status_code, 200)
        st_fail = aethel_sess.get(f"{self.aethel_url}/api/billing/checkout-status/{ci_fail['session_id']}", timeout=5).json()
        self.assertEqual(st_fail["status"], "failed")
        self.assertEqual(st_fail["quota"]["plan_id"], "free")

        # 2) 3D Secure Card Approval -> Aethel upgrades to Ultra (1199 TRY)
        ci_ok = aethel_sess.post(
            f"{self.aethel_url}/api/billing/checkout-intent",
            json={"plan_id": "ultra", "return_url": f"{self.aethel_url}/"},
            timeout=5,
        ).json()["intent"]
        qs_ok = {k: v[0] for k, v in parse_qs(urlparse(ci_ok["checkout_url"]).query).items()}
        bank_sess.post(f"{self.bank_url}/api/aethel/checkout/init", json=qs_ok, headers={"X-CSRF-Token": bank_csrf}, timeout=5)
        pay_3d_ok = bank_sess.post(
            f"{self.bank_url}/api/aethel/checkout/pay",
            json={"session_id": ci_ok["session_id"], "method": "card", "kart_no": card["kart_no"], "skt": card["skt"], "cvv": card["cvv"]},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=5,
        ).json()
        onay_id_ok = pay_3d_ok["checkout"]["onay_id"]
        dec_ok = bank_sess.post(
            f"{self.bank_url}/api/card/decision-3d",
            json={"onay_id": onay_id_ok, "karar": "onay"},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=10,
        )
        self.assertEqual(dec_ok.status_code, 200)
        st_ok = aethel_sess.get(f"{self.aethel_url}/api/billing/checkout-status/{ci_ok['session_id']}", timeout=5).json()
        self.assertEqual(st_ok["status"], "completed")
        self.assertEqual(st_ok["quota"]["plan_id"], "ultra")

        # 3) Cancel flow
        ci_cancel = aethel_sess.post(
            f"{self.aethel_url}/api/billing/checkout-intent",
            json={"plan_id": "plus", "return_url": f"{self.aethel_url}/"},
            timeout=5,
        ).json()["intent"]
        qs_cancel = {k: v[0] for k, v in parse_qs(urlparse(ci_cancel["checkout_url"]).query).items()}
        bank_sess.post(f"{self.bank_url}/api/aethel/checkout/init", json=qs_cancel, headers={"X-CSRF-Token": bank_csrf}, timeout=5)
        cancel_r = bank_sess.post(
            f"{self.bank_url}/api/aethel/checkout/cancel",
            json={"session_id": ci_cancel["session_id"], "reason": "Test iptal"},
            headers={"X-CSRF-Token": bank_csrf},
            timeout=10,
        )
        self.assertEqual(cancel_r.status_code, 200)
        self.assertTrue(cancel_r.json()["webhook_delivered"])
        st_cancel = aethel_sess.get(f"{self.aethel_url}/api/billing/checkout-status/{ci_cancel['session_id']}", timeout=5).json()
        self.assertEqual(st_cancel["status"], "canceled")

        # 4) Security: invalid webhook signature & wrong bank API key rejected with 401
        bad_wh = requests.post(
            f"{self.aethel_url}/api/billing/bank/webhook",
            data=b'{"event":"payment.succeeded","username":"e2e_user2","plan_id":"free"}',
            headers={"Content-Type": "application/json", "X-Aethel-Signature": "sha256=badsignature"},
            timeout=5,
        )
        self.assertEqual(bad_wh.status_code, 401)

        bad_key = requests.get(
            f"{self.aethel_url}/api/billing/bank/verify-intent/{ci_ok['session_id']}",
            headers={"X-Bank-Api-Key": "wrong_key"},
            timeout=5,
        )
        self.assertEqual(bad_key.status_code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
