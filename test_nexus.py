"""
Comprehensive Test Suite for MPR121 Nexus Application Suite
Verifies config persistence, action dispatcher, startup manager, and FastAPI REST endpoints.
"""

import os
import sys
import unittest
import json
import http.server
import socketserver
import threading
import time

from fastapi.testclient import TestClient

import actions
from config_manager import ConfigManager
import startup_manager
from server import app


class TestNexusSuite(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.config_mgr = ConfigManager()

    def test_01_config_manager(self):
        """Test configuration loading, pad updating, and profiles."""
        pad0 = self.config_mgr.get_pad(0)
        self.assertIsNotNone(pad0)
        self.assertEqual(pad0["id"], 0)

        # Update Pad 0 with custom action
        test_action = {
            "type": "shortcut",
            "combo": ["ctrl", "c"],
            "label": "Test Copy"
        }
        ok = self.config_mgr.update_pad(0, {"id": 0, "name": "TestPad", "action": test_action})
        self.assertTrue(ok)

        reloaded = self.config_mgr.get_pad(0)
        self.assertEqual(reloaded["name"], "TestPad")
        self.assertEqual(reloaded["action"]["label"], "Test Copy")

        # Test profile switching
        ok, msg = self.config_mgr.set_active_profile("Media Deck")
        self.assertTrue(ok)
        self.assertEqual(self.config_mgr.config["active_profile"], "Media Deck")

        # Switch back to Productivity
        self.config_mgr.set_active_profile("Productivity")

    def test_02_startup_manager(self):
        """Test Windows autostart persistence installation and removal."""
        initial_state = startup_manager.is_startup_enabled()

        # Enable
        ok, msg = startup_manager.enable_startup(silent=True)
        self.assertTrue(ok)
        self.assertTrue(startup_manager.is_startup_enabled())

        # Verify --no-browser flag in VBS content for silent startup
        vbs_path = os.path.join(startup_manager.STARTUP_FOLDER, startup_manager.VBS_FILENAME)
        with open(vbs_path, "r", encoding="utf-8") as f:
            vbs_content = f.read()
        self.assertIn("--no-browser", vbs_content)

        # Disable
        ok, msg = startup_manager.disable_startup()
        self.assertTrue(ok)
        self.assertFalse(startup_manager.is_startup_enabled())

        # Restore initial state if it was originally enabled
        if initial_state:
            startup_manager.enable_startup(silent=True)

    def test_03_action_dispatcher(self):
        """Test action execution for various types."""
        # 1. None action
        ok, msg = actions.execute_action({"type": "none"})
        self.assertTrue(ok)

        # 2. Hotkey action with standard combo and OEM keys
        ok, msg = actions.execute_action({
            "type": "shortcut",
            "combo": ["ctrl", "c"],
            "label": "Copy"
        })
        self.assertTrue(ok)

        ok, msg = actions.execute_action({
            "type": "shortcut",
            "combo": ["ctrl", "+"],
            "label": "Zoom In"
        })
        self.assertTrue(ok)

        # 3. Media key action
        ok, msg = actions.execute_action({
            "type": "media",
            "command": "volume_up",
            "label": "Vol Up"
        })
        self.assertTrue(ok)

        ok, msg = actions.execute_action({
            "type": "media",
            "command": "play_pause",
            "label": "Play/Pause"
        })
        self.assertTrue(ok)

        # 4. App launching (safe detached process)
        ok, msg = actions.execute_action({
            "type": "app",
            "path": "cmd.exe",
            "args": "/c echo Nexus App Test"
        })
        self.assertTrue(ok)

        # 5. Shell script (powershell & python inline)
        ok, msg = actions.execute_action({
            "type": "script",
            "script_type": "powershell",
            "command": "Write-Output 'Nexus Script OK'"
        })
        self.assertTrue(ok)

        ok, msg = actions.execute_action({
            "type": "script",
            "script_type": "python",
            "command": "import sys; sys.exit(0)"
        })
        self.assertTrue(ok)

        # 6. Type text with quotes, multi-line, and symbols
        ok, msg = actions.execute_action({
            "type": "type_text",
            "text": "Testing 'single' & \"double\" quotes\nNewLine!"
        })
        self.assertTrue(ok)

        # 7. Webhook action (tested against local test server)
        received_requests = []
        class WebhookHandler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                received_requests.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
            def log_message(self, *args):
                pass

        test_server = socketserver.TCPServer(("127.0.0.1", 18888), WebhookHandler)
        server_thread = threading.Thread(target=test_server.handle_request, daemon=True)
        server_thread.start()

        ok, msg = actions.execute_action({
            "type": "webhook",
            "url": "http://127.0.0.1:18888/test_hook",
            "method": "POST",
            "body": '{"event": "test"}'
        })
        self.assertTrue(ok)
        time.sleep(0.5)
        self.assertEqual(len(received_requests), 1)
        test_server.server_close()

    def test_04_api_endpoints(self):
        """Test FastAPI REST endpoints."""
        # Status
        res = self.client.get("/api/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("device_connected", data)
        self.assertIn("active_profile", data)
        self.assertIn("pad_count", data)

        # Ports API
        res = self.client.get("/api/ports")
        self.assertEqual(res.status_code, 200)
        ports_data = res.json()
        self.assertIn("ports", ports_data)
        self.assertIn("configured_port", ports_data)

        # Port configuration
        res = self.client.post("/api/device/port", json={"port": "AUTO"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["port"], "AUTO")

        # Config
        res = self.client.get("/api/config")
        self.assertEqual(res.status_code, 200)
        cfg = res.json()
        self.assertEqual(len(cfg["pads"]), 12)

        # Update Pad 5
        pad_payload = {
            "id": 5,
            "name": "API Test Pad",
            "action": {"type": "media", "command": "play_pause", "label": "Play/Pause"},
            "color": "#39ff14"
        }
        res = self.client.post("/api/pads/5", json=pad_payload)
        self.assertEqual(res.status_code, 200)

        # Verify pad action is preserved on disk
        saved_config = self.config_mgr.load()
        pad5 = [p for p in saved_config["pads"] if p["id"] == 5][0]
        self.assertEqual(pad5["action"]["command"], "play_pause")

        # Trigger Pad 5
        res = self.client.post("/api/trigger/5")
        self.assertEqual(res.status_code, 200)
        trig_data = res.json()
        self.assertEqual(trig_data["pad_id"], 5)
        self.assertTrue(trig_data["success"])

        # Profiles
        res = self.client.get("/api/profiles")
        self.assertEqual(res.status_code, 200)
        profiles = res.json()["profiles"]
        self.assertIn("Media Deck", profiles)

        # Load profile
        res = self.client.post("/api/profiles/load", json={"name": "Productivity"})
        self.assertEqual(res.status_code, 200)

        # Autostart toggle
        res = self.client.post("/api/system/startup", json={"enable": True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["enabled"])

        res = self.client.post("/api/system/startup", json={"enable": False})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["enabled"])

        # Restore autostart persistence so Windows boots with Nexus active
        res = self.client.post("/api/system/startup", json={"enable": True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["enabled"])

    def test_05_static_files(self):
        """Test serving HTML dashboard and assets."""
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("MPR121 NEXUS", res.text)
        self.assertIn("ELECTRODE ARRAY", res.text)

        res = self.client.get("/style.css")
        self.assertEqual(res.status_code, 200)
        self.assertIn("--hud-alert: #ff073a", res.text)

        res = self.client.get("/app.js")
        self.assertEqual(res.status_code, 200)
        self.assertIn("updateTelemetry", res.text)
        self.assertIn("onPadSensitivityChanged", res.text)

    def test_06_pad_sensitivity(self):
        """Test per-pad sensitivity configuration, persistence, and REST endpoints."""
        # 1. Update pad sensitivity via API
        res = self.client.post("/api/pads/2/sensitivity", json={"sensitivity": 80})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["pad_id"], 2)
        self.assertEqual(data["sensitivity"], 80)
        self.assertEqual(data["threshold"], 20)  # 100 - 80 = 20

        # 2. Verify persistence on disk via config_mgr
        fresh_config = self.config_mgr.load()
        pad2 = [p for p in fresh_config["pads"] if p["id"] == 2][0]
        self.assertEqual(pad2["sensitivity"], 80)
        self.assertEqual(pad2["threshold"], 20)

        # 3. Test boundary clamping
        res = self.client.post("/api/pads/2/sensitivity", json={"sensitivity": 120})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["sensitivity"], 95)
        self.assertEqual(res.json()["threshold"], 5)

        res = self.client.post("/api/pads/2/sensitivity", json={"sensitivity": -10})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["sensitivity"], 5)
        self.assertEqual(res.json()["threshold"], 95)

        # 4. Custom threshold override
        res = self.client.post("/api/pads/2/sensitivity", json={"sensitivity": 60, "threshold": 35})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["sensitivity"], 60)
        self.assertEqual(res.json()["threshold"], 35)

        # 5. Invalid pad ID error handling
        res = self.client.post("/api/pads/99/sensitivity", json={"sensitivity": 50})
        self.assertEqual(res.status_code, 400)

        # 6. Verify POST /api/pads/{pad_id} preserves custom sensitivity when omitted
        res_update = self.client.post("/api/pads/2", json={
            "name": "Customized Pad 2",
            "action": {"type": "shortcut", "combo": ["ctrl", "t"], "label": "New Tab"}
        })
        self.assertEqual(res_update.status_code, 200)
        updated_pad = res_update.json()["pad"]
        self.assertEqual(updated_pad["sensitivity"], 60)
        self.assertEqual(updated_pad["threshold"], 35)

        # 7. Verify profile loading ensures all pads have sensitivity and threshold
        res_profile = self.client.post("/api/profiles/load", json={"name": "Media Deck"})
        self.assertEqual(res_profile.status_code, 200)
        media_pads = res_profile.json()["pads"]
        for p in media_pads:
            self.assertIn("sensitivity", p)
            self.assertIn("threshold", p)

        # 8. Test real-time WebSocket set_sensitivity command
        with self.client.websocket_connect("/ws") as ws:
            init_msg = ws.receive_json()
            self.assertEqual(init_msg.get("type"), "init")

            ws.send_json({
                "action": "set_sensitivity",
                "pad_id": 3,
                "sensitivity": 75,
                "threshold": 25
            })
            msg = ws.receive_json()
            self.assertEqual(msg.get("type"), "pad_sensitivity_updated")
            self.assertEqual(msg.get("pad_id"), 3)
            self.assertEqual(msg.get("sensitivity"), 75)
            self.assertEqual(msg.get("threshold"), 25)

        # 9. Verify HTML and CSS contain sensitivity components
        res_html = self.client.get("/")
        self.assertIn("inspectorSensSlider", res_html.text)
        self.assertIn("TRIGGER SENSITIVITY", res_html.text)

        res_css = self.client.get("/style.css")
        self.assertIn("card-sens-slider", res_css.text)
        self.assertIn("thresh-line", res_css.text)


if __name__ == "__main__":
    unittest.main()
