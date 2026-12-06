import threading
import time

from brain.body import GESTURES, MOODS, FakeBody, SerialBody, make_body


class FakeSerial:
    """Stand-in for serial.Serial: records writes, serves canned lines on readline."""

    def __init__(self, port=None, baud=None, timeout=None, *, lines=(), write_error=None):
        self.written = []
        self.lines = list(lines)
        self.write_error = write_error
        self.closed = False

    def write(self, data):
        if self.write_error:
            raise self.write_error
        self.written.append(data)

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        time.sleep(0.01)
        return b""

    def close(self):
        self.closed = True


def test_fake_records_commands():
    body = FakeBody()
    body.face("angry")
    body.move("nod")
    assert body.log == ["FACE angry", "MOVE nod"]


def test_unknown_mood_becomes_neutral():
    body = FakeBody()
    body.face("ecstatic")
    assert body.log == ["FACE neutral"]


def test_unknown_gesture_ignored():
    body = FakeBody()
    body.move("moonwalk")
    assert body.log == []


def test_all_known_moods_and_gestures_pass_through():
    body = FakeBody()
    for m in MOODS:
        body.face(m)
    for g in GESTURES:
        body.move(g)
    assert body.log == [f"FACE {m}" for m in MOODS] + [f"MOVE {g}" for g in GESTURES]


def test_serial_writes_newline_terminated_lines():
    ser = FakeSerial()
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    body.face("happy")
    body.move("wave")
    body.close()
    assert ser.written == [b"FACE happy\n", b"MOVE wave\n"]
    assert ser.closed


def test_serial_write_error_swallowed():
    ser = FakeSerial(write_error=OSError("unplugged"))
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    body.face("happy")  # must not raise
    body.move("nod")
    body.close()


def test_button_line_calls_callback():
    ser = FakeSerial(lines=[b"READY\n", b"BTN\n"])
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    pressed = threading.Event()
    body.on_button(pressed.set)
    assert pressed.wait(1.0)
    body.close()


def test_button_without_callback_is_harmless():
    ser = FakeSerial(lines=[b"BTN\n"])
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    time.sleep(0.1)
    body.close()


def test_make_body_without_port_is_fake():
    assert isinstance(make_body(None), FakeBody)
    assert isinstance(make_body(""), FakeBody)


def test_make_body_falls_back_to_fake_when_port_fails(capsys):
    body = make_body("/dev/does-not-exist-123")
    assert isinstance(body, FakeBody)
    assert "does-not-exist-123" in capsys.readouterr().out


def test_talk_lines_on_fake_and_serial_body():
    fake = FakeBody()
    fake.talk(True)
    fake.talk(False)
    assert fake.log == ["TALK 1", "TALK 0"]
    port = FakeSerial()
    body = SerialBody("COM9", serial_factory=lambda *a, **k: port)
    body.talk(True)
    assert port.written == [b"TALK 1\n"]


def test_check_ok_when_board_answers_ready():
    ser = FakeSerial(lines=[b"# MODE_TEST\r\n", b"READY\r\n"])
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    assert body.check(timeout_s=0.5) is None
    assert ser.written == [b"PING\n"]


def test_check_reports_another_sketch():
    ser = FakeSerial(lines=[b"Format : ID POSITION   (ex : 1 512)\r\n"])
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: ser)
    problem = body.check(timeout_s=0.1)
    assert "another sketch" in problem and "Format : ID POSITION" in problem


def test_check_reports_silence():
    body = SerialBody("/dev/x", serial_factory=lambda *a, **k: FakeSerial())
    assert "no answer" in body.check(timeout_s=0.1)


def test_make_body_warns_about_wrong_firmware(monkeypatch, capsys):
    import brain.body as body_mod
    ser = FakeSerial(lines=[b"ID = 1 ou 2\r\n"])
    real = body_mod.SerialBody
    monkeypatch.setattr(body_mod, "SerialBody", lambda port: real(port, serial_factory=lambda *a, **k: ser))
    body = make_body("/dev/x")
    assert isinstance(body, real)
    assert "WARNING /dev/x" in capsys.readouterr().out
