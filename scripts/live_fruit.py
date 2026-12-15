"""Serial controller for hand tapping. No raw audio leaves the ESP32 in live mode."""
import argparse
import time
from pathlib import Path
import json
import os

from verify_resume_hil import Client, parse


def query(client, command):
    client.command(command)
    return client.line()


def check_device(c):
    time.sleep(0.4)
    c.s.reset_input_buffer()
    info = query(c, "INFO")
    if not all(s in info for s in ("protocol=COCO_F32_3", "ready=1", "mic=i2s_running")):
        raise RuntimeError(info)
    stat = parse(query(c, "MICSTAT"))
    if stat.get("active") != "1" or stat.get("warmup_left") != "0":
        raise RuntimeError("Microphone not ready")
    return info


def session(c, fruit):
    command = "BEGIN"
    live = False
    try:
        while True:
            if command == "MORE":
                print("Tiếp tục cùng trái trong 60 giây. Đổi trái thì nhấn Ctrl+C.")
            input("Nhấn Enter khi đã sẵn sàng. ")
            ack = query(c, f"LIVE {command} {fruit}")
            if ack == "ERR live_expired":
                print("Phiên đã hết hạn và đã xóa các lần gõ cũ. Hãy bắt đầu lại.")
                return
            if not ack.startswith("LISTEN "):
                raise RuntimeError(ack)
            live = True
            retained = int(parse(ack)["retained_taps"])
            need = 5-retained if retained<5 else 7-retained
            print(f"Đợi nửa giây rồi gõ {need} lần, cách nhau khoảng 0,7 giây.")
            input("Đợi nửa giây sau lần cuối rồi nhấn Enter. Mỗi lượt tối đa 20 giây. ")
            result = query(c, f"LIVE END {fruit}")
            if result == "ERR live_expired":
                print("Đã quá 20 giây thu. Phiên đã bị hủy, hãy bắt đầu lại.")
                return
            data = parse(result)
            if not result.startswith("LIVE ") or int(data["id"]) != fruit:
                raise RuntimeError(result)
            print("Số lần gõ hợp lệ",data["taps"])
            print("Loại theo phổ",data["spectrum_rejected"],"· Bão hòa",data["clipped"],"· Mất tín hiệu",data["dropout"],
                  "· Tín hiệu yếu",data["weak"],"· Sát biên",data["incomplete"])
            if data.get("conflict")=="1":
                print("Hai mô hình dự đoán khác lớp.")
            if int(data["taps"]) >= 5 and float(data["agreement"]) < 1:
                print("Các lần gõ cho kết quả khác nhau.")
            if data["more"] == "1":
                print("Chưa đủ bằng chứng. Giữ nguyên trái này.")
                command = "MORE"
                continue
            live = False
            if data["state"] == "accepted" and data["class"] in ("0","1","2"):
                print("Dự đoán thử nghiệm",["premature","mature","overmature"][int(data["class"])])
            else:
                print("Không đủ đồng thuận để kết luận.")
            return
    finally:
        if live:
            c.command("CANCEL")


def verify(c, folder):
    """Transport only. Evaluation of the returned events happens on WSL."""
    info = check_device(c)
    if "efuse_mac_raw=c878e48fcba4" not in info:
        raise RuntimeError(info)
    results = {"info":info,"checks":{}, "commands":[]}
    def record(command):
        c.command(command)
        response = c.line(allow_error=True)
        results["commands"].append([command,response])
        return response
    record("MICSTAT")
    with (folder/"check.bin").open("rb") as f:
        for i,(name, expected) in enumerate(json.loads((folder/"expected.json").read_text()).items()):
            payload = f.read(expected["frames"]*2)
            c.payload("TAPCHECK",i,payload)
            results["checks"][name] = c.line()
    results["cache_checks"] = []
    for count in (5,7):
        responses = [query(c, "BEGIN 910")]
        with (folder/"windows.f32").open("rb") as windows:
            for seq in range(count):
                c.payload("WAVEADD",910,windows.read(3200*4),seq)
                responses.append(c.line())
        responses.append(query(c,"END 910"))
        results["cache_checks"].append(responses)
    record("LIVE BEGIN 901")
    record("LIVE END 902")
    record("BEGIN 902")
    record("MIC STOP")
    time.sleep(1.1)
    record("LIVE END 901")
    record("LIVE MORE 902")
    record("LIVE MORE 901")
    time.sleep(1.1)
    record("LIVE END 901")
    record("CANCEL")
    record("LIVE END 901")
    record("MICSTAT")
    record("INFO")
    (folder/"usb.json").write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps(results,indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", required=True)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--fruit", type=int)
    action.add_argument("--verify", type=Path, help="Fixture directory for transport checks")
    action.add_argument("--cancel", action="store_true")
    args = ap.parse_args()
    if args.fruit is not None and not 1 <= args.fruit <= 4294967295:
        ap.error("Fruit ID must fit a positive uint32")
    with ((args.verify/"usb.log").open("w") if args.verify else open(os.devnull,"w")) as log:
        client = Client(args.port,log)
        try:
            if args.verify:
                verify(client,args.verify)
            elif args.cancel:
                time.sleep(0.4)
                client.s.reset_input_buffer()
                print(query(client,"CANCEL"))
            else:
                check_device(client)
                session(client,args.fruit)
        finally:
            client.s.close()


if __name__ == "__main__":
    main()
