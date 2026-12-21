"""Read CoCoNac by BLE only. Use the pinned Mac target or pass --mac and --peripheral."""
import argparse
import asyncio
import plistlib
import sys
from pathlib import Path

import ble_update as ota

SUFFIX = '-77c9-4ed8-929b-0043434e4143'
FIELDS = {'93fc2201'+SUFFIX: 'Lượt đo', '93fc2202'+SUFFIX: 'Kết quả gần nhất',
          '93fc2204'+SUFFIX: 'Pin'}
BUILD = '93fc2203'+SUFFIX


def display(raw):
    text = bytes(raw).decode('utf-8', 'replace')
    for token, label in [('DUA NON','Dừa non'), ('DUA VUA','Dừa vừa'), ('DUA GIA','Dừa già'),
                         ('GO LAI','Gõ lại'), ('SAN SANG','Sẵn sàng'),
                         ('CHUA CO KET QUA','Chưa có kết quả'), ('PIN N/A','Chưa có số đo')]:
        text = text.replace(token, label)
    return text


async def monitor(uid, mac, seconds):
    from bleak import BleakClient
    print('Đang kết nối CoCoNac qua Bluetooth…', flush=True)
    async with BleakClient(await ota.find(uid), timeout=12) as client:
        status = await ota.read(client, mac)
        if not client.services.get_characteristic(BUILD):
            raise SystemExit(f'Bản {status.release} chưa có dịch vụ hiển thị 2200.')
        model = display(await client.read_gatt_char('2a24'))
        name = 'CoCoNac' if model == 'CoCoNac' else f'CoCoNac · {model}'
        version = display(await client.read_gatt_char(BUILD))
        print(f'{name} · Firmware {version} · app{status.slot} · BLE OTA sẵn sàng', flush=True)
        values = {}

        def show(char, data):
            value = display(data)
            if values.get(char.uuid) != value:
                values[char.uuid] = value
                print(f'{FIELDS[char.uuid]} · {value}', flush=True)

        for key in FIELDS:
            char = client.services.get_characteristic(key)
            if not char:
                raise SystemExit('Thiếu kênh hiển thị. Kết nối lại và kiểm tra dịch vụ 2200.')
            await client.start_notify(char, show)
            show(char, await client.read_gatt_char(char))
        print('Đang theo dõi. Nhấn Ctrl+C để ngắt kết nối.', flush=True)
        deadline = asyncio.get_running_loop().time()+seconds
        while client.is_connected:
            if seconds and asyncio.get_running_loop().time() >= deadline:
                return
            await asyncio.sleep(.5)
        raise SystemExit('Đã mất kết nối Bluetooth.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mac')
    parser.add_argument('--peripheral')
    parser.add_argument('--seconds', type=int, default=0)
    a = parser.parse_args()
    plist = Path.home()/'Library/LaunchAgents/vn.coconac.ble-ota.plist'
    if not (a.mac or a.peripheral) and sys.platform=='darwin' and plist.exists():
        args = plistlib.loads(plist.read_bytes())['ProgramArguments']
        a.mac = args[args.index('--mac')+1]
        a.peripheral = args[args.index('--peripheral')+1]
    if not (a.mac and a.peripheral) or a.seconds<0:
        parser.error('Pass both --mac and --peripheral, or use the installed Mac updater.')
    try:
        asyncio.run(monitor(a.peripheral, ota.base_mac(a.mac), a.seconds))
    except KeyboardInterrupt:
        pass


if __name__=='__main__':
    main()
