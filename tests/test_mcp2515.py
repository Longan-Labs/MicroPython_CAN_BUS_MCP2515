"""CPython regression tests with a register-level SPI stub (no CAN hardware)."""
import sys
import time
import types
import unittest

# Import the public MicroPython entry point without a target MCU.
class Pin:
    OUT = 1

    def __init__(self, number, mode=None):
        self.number = number
        self.level = 1

    def value(self, value=None):
        if value is not None:
            self.level = value
        return self.level


class MachineSPI:
    MSB = 0

    def __init__(self, *args, **kwargs):
        self.written = []

    def write(self, tx):
        self.written.append(bytes(tx))

    def write_readinto(self, tx, rx):
        self.written.append(bytes(tx))
        rx[0] = 0xA5


sys.modules["machine"] = types.SimpleNamespace(Pin=Pin, SPI=MachineSPI)
if not hasattr(time, "sleep_us"):
    time.sleep_us = lambda us: None

from canbus import Can, CanError, CanMsg
from canbus.internal.can import CANINTF, ERROR, INSTRUCTION, REGISTER, RXBnCTRL_RTR, STAT, TXBnCTRL
from canbus.internal.can.can import CANFrame, CAN_EFF_FLAG, CAN_RTR_FLAG
from canbus.internal.can.mcp2515 import CAN, RXB, TXB
from canbus.internal.spi.spi_pico import SPIPICO


class RegisterSPI:
    """Models MCP2515 READ, WRITE, BIT MODIFY and READ STATUS transactions."""
    def __init__(self):
        self.reg = bytearray(256)
        self.active = False
        self.fail_after = None
        self.count = 0

    def start(self):
        assert not self.active, "CS still asserted"
        self.active = True
        self.parts = []
        self.count = 0

    def end(self):
        self.active = False

    def transfer(self, value=0, read=False):
        assert self.active
        self.count += 1
        if self.fail_after == self.count:
            raise OSError("simulated SPI failure")
        self.parts.append(value)
        cmd = self.parts[0]
        pos = len(self.parts)
        if cmd == INSTRUCTION.INSTRUCTION_READ_STATUS and pos == 2:
            flags = self.reg[REGISTER.MCP_CANINTF]
            return ((STAT.STAT_RX0IF if flags & CANINTF.CANINTF_RX0IF else 0)
                    | (STAT.STAT_RX1IF if flags & CANINTF.CANINTF_RX1IF else 0))
        if cmd == INSTRUCTION.INSTRUCTION_READ and pos >= 3:
            return self.reg[self.parts[1] + pos - 3]
        if cmd == INSTRUCTION.INSTRUCTION_WRITE and pos >= 3:
            self.reg[self.parts[1] + pos - 3] = value
        if cmd == INSTRUCTION.INSTRUCTION_BITMOD and pos == 4:
            reg, mask, data = self.parts[1:]
            self.reg[reg] = (self.reg[reg] & ~mask) | (data & mask)
            # Model successful transmission completing immediately.
            if reg in [b.CTRL for b in TXB]:
                self.reg[reg] &= ~TXBnCTRL.TXB_TXREQ
        return None

    def load(self, driver, index, can_id, payload, remote=False, dlc=None):
        rxb = RXB[index]
        ext = bool(can_id & CAN_EFF_FLAG)
        header = driver.prepareId(ext, can_id & 0x1FFFFFFF)
        self.reg[rxb.SIDH:rxb.SIDH+4] = header
        self.reg[rxb.SIDH+4] = len(payload) if dlc is None else dlc
        self.reg[rxb.CTRL] = RXBnCTRL_RTR if remote else 0
        self.reg[rxb.DATA:rxb.DATA+8] = bytes(payload).ljust(8, b'\x00')
        self.reg[REGISTER.MCP_CANINTF] |= rxb.CANINTFRXnIF


class CANRegression(unittest.TestCase):
    def setUp(self):
        self.spi = RegisterSPI()
        self.can = Can(spics=7)
        self.assertEqual(self.can.can.SPI._SPICS.number, 7)
        self.driver = CAN(self.spi)
        self.can.can = self.driver

    def load(self, index, can_id, payload, remote=False, dlc=None):
        self.spi.load(self.driver, index, can_id, payload, remote, dlc)

    def test_allocating_receive_and_explicit_buffer(self):
        for length in range(9):
            for index in (0, 1):
                for can_id in (0x123, CAN_EFF_FLAG | 0x1ABCDEF):
                    for explicit in (False, True):
                        with self.subTest(length=length, index=index, can_id=hex(can_id), explicit=explicit):
                            self.can.clearInterrupts()
                            payload = bytes(range(length))
                            self.load(index, can_id, payload)
                            if explicit:
                                rc, msg = self.driver.readMessage(index)
                                self.assertEqual(msg.can_id, can_id)
                            else:
                                rc, msg = self.can.recv()
                                self.assertEqual(msg.can_id, can_id & 0x1FFFFFFF)
                                self.assertEqual(msg.is_extended_id, bool(can_id & CAN_EFF_FLAG))
                                self.assertFalse(self.can.checkReceive())
                            self.assertEqual(rc, ERROR.ERROR_OK)
                            self.assertEqual(msg.dlc, length)
                            self.assertEqual(msg.data, payload)
                            self.assertEqual(len(msg.data), length)
                            self.assertFalse(self.spi.active)

    def test_receive_into_reuse_and_send(self):
        target = CanMsg(0, bytearray(8))
        data = target.data
        for index in (0, 1):
            for can_id in (0x456, CAN_EFF_FLAG | 0x12345678):
                for length in range(9):
                    with self.subTest(index=index, can_id=hex(can_id), length=length):
                        payload = bytes(range(length))
                        self.load(index, can_id, payload)
                        self.assertEqual(self.can.recvinto(target), ERROR.ERROR_OK)
                        self.assertIs(target.data, data)
                        self.assertEqual(target.dlc, length)
                        self.assertEqual(data[:length], payload)
                        self.assertEqual(self.can.send(target), ERROR.ERROR_OK)
                        tx = TXB[0]
                        self.assertEqual(self.spi.reg[tx.SIDH+4], length)
                        self.assertEqual(self.spi.reg[tx.DATA:tx.DATA+length], payload)
                        self.assertFalse(self.spi.active)

    def test_short_buffer_retry_preserves_frame(self):
        for index in (0, 1):
            for capacity in range(8):
                with self.subTest(index=index, capacity=capacity):
                    self.can.clearInterrupts()
                    payload = b"ABCDEFGH"
                    self.load(index, 0x456, payload)
                    target = CanMsg(0x11, bytearray([0x55] * capacity))
                    snapshot = (target.can_id, target.dlc, bytes(target.data))
                    self.assertEqual(self.can.recvinto(target), CanError.ERROR_SHORTBUF)
                    self.assertEqual((target.can_id, target.dlc, bytes(target.data)), snapshot)
                    self.assertTrue(self.can.checkReceive())
                    self.assertFalse(self.spi.active)
                    target = CanMsg(0, bytearray(8))
                    self.assertEqual(self.can.recvinto(target), ERROR.ERROR_OK)
                    self.assertEqual(target.data, payload)
                    self.assertFalse(self.can.checkReceive())

    def test_pending_buffer_selection(self):
        # Reproduce the stale RX index after an explicit clear.
        for receive_into in (False, True):
            self.can.clearInterrupts()
            target = CanMsg(0, bytearray(8))
            def read_id():
                if receive_into:
                    self.assertEqual(self.can.recvinto(target), ERROR.ERROR_OK)
                    return target.can_id
                rc, msg = self.can.recv()
                self.assertEqual(rc, ERROR.ERROR_OK)
                return msg.can_id
            self.load(0, 0x111, b"A")
            self.load(1, 0x222, b"B")
            self.assertEqual(read_id(), 0x111)
            self.assertEqual(self.driver.mcp2515_rx_index, 1)
            self.can.clearInterrupts()
            self.assertEqual(self.driver.mcp2515_rx_index, 0)
            self.load(0, 0x333, b"C")
            self.assertTrue(self.can.checkReceive())
            self.assertEqual(read_id(), 0x333)
            # Index preference must not hide a sole RXB0 frame even if stale.
            self.driver.mcp2515_rx_index = 1
            self.load(0, 0x444, b"D")
            self.assertEqual(read_id(), 0x444)
            # If both are full, honor the saved order.
            self.driver.mcp2515_rx_index = 1
            self.load(0, 0x555, b"E")
            self.load(1, 0x666, b"F")
            self.assertEqual(read_id(), 0x666)
            self.assertEqual(read_id(), 0x555)
            self.assertFalse(self.can.checkReceive())

    def test_empty_and_no_message(self):
        for msg in (CanMsg(0x123), CanMsg(0x123, None), CanMsg(0x123, b"")):
            self.assertEqual(msg.dlc, 0)
            self.assertEqual(msg.data, b"")
            self.assertEqual(self.can.send(msg), ERROR.ERROR_OK)
            self.assertEqual(self.spi.reg[TXB[0].SIDH+4], 0)
        frame = CANFrame(0x123, b"AB")
        frame.data = None
        self.assertEqual(frame.data, b"")
        self.assertEqual(frame.dlc, 0)
        rc, msg = self.can.recv()
        self.assertEqual(rc, ERROR.ERROR_NOMSG)
        self.assertEqual(msg.dlc, 0)
        self.assertEqual(msg.data, b"")
        self.load(0, 0x123, b"", dlc=9)
        rc, msg = self.can.recv()
        self.assertEqual(rc, ERROR.ERROR_FAIL)
        self.assertEqual(msg.dlc, 0)
        self.assertFalse(self.can.checkReceive())

    def test_read_registers_length_independence_and_failure(self):
        self.spi.reg[0x10:0x20] = bytes(range(16))
        first = self.driver.readRegisters(0x10, 13)
        second = self.driver.readRegisters(0x15, 2)
        self.assertEqual(first, list(range(13)))
        self.assertEqual(second, [5, 6])
        self.assertIsNot(first, second)
        with self.assertRaises(ValueError):
            self.driver.readRegisters(0x10, 3, bytearray(2))
        self.assertFalse(self.spi.active)
        for method in (lambda: self.driver.readRegisters(0x10, 4),
                       lambda: self.driver.readRegister(0x10),
                       lambda: self.driver.setRegister(0x10, 1),
                       lambda: self.driver.setRegisters(0x10, b"XY"),
                       lambda: self.driver.modifyRegister(0x10, 7, 0),
                       self.driver.getStatus):
            self.spi.fail_after = 2
            with self.assertRaises(OSError):
                method()
            self.assertFalse(self.spi.active)
        self.spi.fail_after = None
        self.assertEqual(self.driver.readRegister(0x10), 0)

    def test_spi_exception_during_receive_preserves_pending(self):
        self.load(1, 0x111, b"AB")
        target = CanMsg(0x777, bytearray(8))
        self.spi.fail_after = 3
        with self.assertRaises(OSError):
            self.can.recvinto(target)
        self.assertFalse(self.spi.active)
        self.assertEqual(target.can_id, 0x777)
        self.spi.fail_after = None
        self.assertTrue(self.can.checkReceive())
        self.assertEqual(self.can.recvinto(target), ERROR.ERROR_OK)
        self.assertEqual(target.data[:target.dlc], b"AB")

    def test_read_only_destination_keeps_pending(self):
        self.load(0, 0x123, b"AB")
        msg = CanMsg(0x555, b"XX")
        with self.assertRaises(TypeError):
            self.can.recvinto(msg)
        self.assertFalse(self.spi.active)
        self.assertTrue(self.can.checkReceive())
        self.assertEqual((msg.can_id, msg.data), (0x555, b"XX"))
        rc, received = self.can.recv()
        self.assertEqual(rc, ERROR.ERROR_OK)
        self.assertEqual(received.data, b"AB")

    def test_spi_per_instance_buffer_and_cs(self):
        a, b = SPIPICO(cs=7), SPIPICO(cs=8)
        self.assertIsNot(a._tx, b._tx)
        self.assertIsNot(a._rx, b._rx)
        a.start()
        self.assertEqual(a._SPICS.level, 0)
        self.assertEqual(a.transfer(0x23, read=True), 0xA5)
        a.transfer(0x42)
        a.end()
        self.assertEqual(a._SPI.written, [b"#", b"B"])
        self.assertEqual(a._SPICS.level, 1)
        self.assertEqual(b._SPI.written, [])

    def test_status_decode_and_remote_receive(self):
        self.assertIn("Normal-mode", CanError.decode(status=0))
        self.assertIn("Rcvbuf0-full", CanError.decode(interrupt=1))
        self.assertIn("} {", CanError.decode(txctl=0, interrupt=1))
        self.load(0, 0x123, b"AB", remote=True)
        rc, msg = self.can.recv()
        self.assertEqual(rc, ERROR.ERROR_OK)
        self.assertTrue(msg.is_remote_frame)


if __name__ == "__main__":
    unittest.main()
