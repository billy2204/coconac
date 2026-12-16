"""Simulate BLE characteristics, loss, retries, invalid frames and ACKs."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave
import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import mic_batch as m


class Board:
    def __init__(self, key, *, corrupt=False, wrong=False, lose=False):
        self.hello = b'CC10'+os.urandom(16)
        self.aes = AESGCM(key)
        self.ack = None
        self.lose = lose
        self.corrupt = corrupt
        self.wrong = wrong
        self.starts = []
        x = np.round(80000*np.sin(2*np.pi*1000*np.arange(160000)/16000)+23000).astype('<i4')
        self.raw = x.view('u1').reshape(-1,4)[:,:3].tobytes()

    async def read_gatt_char(self, uuid):
        assert uuid == m.CONTROL
        return self.hello

    async def start_notify(self, uuid, callback):
        assert uuid == m.DATA
        self.notify = callback

    async def write_gatt_char(self, uuid, control, response):
        assert uuid == m.CONTROL and response
        if len(control)==4:
            offset, = struct.unpack('<I',control)
        elif hasattr(self,'wire'):
            self.ack = self.aes.decrypt(control[:12],control[12:],self.aad+self.wire[:12])
            return
        else:
            iv = control[:12]
            assert self.aes.decrypt(iv,control[12:],self.hello) == b'R'
            self.aad = self.hello+iv
            header = struct.pack('<QIIIIQIII', 1 if self.wrong else 0xc878e48fcba4,
                                 2026121706,1,16000,160000,1024,0,0,1200)
            nonce = os.urandom(12)
            self.wire = nonce+self.aes.encrypt(nonce,header+self.raw,self.aad)
            if self.corrupt:
                self.wire = self.wire[:-1]+bytes([self.wire[-1]^1])
            offset = 0
        self.starts.append(offset)
        for i in range(offset,len(self.wire),508):
            if self.lose and i==508:
                self.lose=False
                continue
            self.notify(None,struct.pack('<I',i)+self.wire[i:i+508])


class BatchTest(unittest.IsolatedAsyncioTestCase):
    async def test_transfer(self):
        for remaining,loss in [(3,False),(1,True)]:
            board = Board(os.urandom(32),lose=loss)
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                result = await m.receive(board,board.aes,folder,remaining)
                self.assertEqual(result['peak_hz'],1000)
                self.assertEqual(board.ack,b'S' if remaining==1 else b'N')
                self.assertEqual(board.starts,[0,508] if loss else [0])
                with wave.open(str(next(folder.glob('*-raw.wav')))) as f:
                    self.assertEqual((f.getsampwidth(),f.getframerate(),f.getnframes()),(3,16000,160000))
                    self.assertEqual(f.readframes(160000),board.raw)

    async def test_reject(self):
        for opts, error in [({'corrupt':True},InvalidTag),({'wrong':True},ValueError)]:
            board = Board(os.urandom(32),**opts)
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(error):
                    await m.receive(board,board.aes,Path(tmp),1)
                self.assertIsNone(board.ack)
                self.assertFalse(list(Path(tmp).iterdir()))

if __name__ == '__main__':
    unittest.main()
