"""Talk to the ESP32 body from the laptop, without the brain.

    pip install pyserial
    python firmware/tools/body_console.py            # finds the Nano ESP32 by itself
    python firmware/tools/body_console.py COM5       # or give the port

Type a mood (happy), a gesture (nod), or any raw command (SERVO SCAN, LOOK 50 0).
`demo` plays every mood and gesture, `ports` lists serial ports, `quit` exits.
Everything the board sends (READY, BTN, # info lines) is printed as it arrives.
Close the Arduino Serial Monitor first: only one program can open the port.
"""
import sys
import threading
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("pyserial is missing: pip install pyserial")

MOODS = ("neutral", "happy", "angry", "sad", "tired", "listening", "thinking", "talking")
GESTURES = ("wave", "nod", "shake", "flex", "rest")
ARDUINO_VID = 0x2341


def find_port() -> str | None:
    ports = list(list_ports.comports())
    for p in ports:
        if p.vid == ARDUINO_VID or "nano esp32" in (p.description or "").lower():
            return p.device
    return ports[0].device if len(ports) == 1 else None


def show_ports() -> None:
    for p in list_ports.comports():
        print(f"  {p.device:10} {p.description}")


def reader(ser: serial.Serial, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            raw = ser.readline()
        except serial.SerialException as e:
            print(f"\n[serial error: {e}]")
            stop.set()
            return
        if raw:
            text = raw.decode(errors="replace").rstrip()
            print(f"\r<< {text}\n> ", end="", flush=True)


def to_command(text: str) -> str:
    word = text.strip().lower()
    if word in MOODS:
        return f"FACE {word}"
    if word in GESTURES:
        return f"MOVE {word}"
    return text.strip()


def send(ser: serial.Serial, cmd: str) -> None:
    print(f">> {cmd}")
    ser.write((cmd + "\n").encode())


def demo(ser: serial.Serial) -> None:
    for mood in MOODS:
        send(ser, f"FACE {mood}")
        time.sleep(1.5)
    send(ser, "FACE neutral")
    for gesture in GESTURES:
        send(ser, f"MOVE {gesture}")
        time.sleep(2.0)
    send(ser, "MOVE nod")


def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    if not port:
        print("No board found. Plug the Nano ESP32 in, or pass the port (e.g. COM5). Ports:")
        show_ports()
        sys.exit(1)

    ser = serial.Serial(port, 115200, timeout=0.2)
    print(f"Connected to {port}. Type a mood, a gesture, a raw command, 'demo' or 'quit'.")
    stop = threading.Event()
    threading.Thread(target=reader, args=(ser, stop), daemon=True).start()
    send(ser, "PING")

    try:
        while not stop.is_set():
            text = input("> ").strip()
            if not text:
                continue
            if text.lower() in ("quit", "exit", "q"):
                break
            if text.lower() == "demo":
                demo(ser)
            elif text.lower() == "ports":
                show_ports()
            else:
                send(ser, to_command(text))
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        stop.set()
        ser.close()


if __name__ == "__main__":
    main()
