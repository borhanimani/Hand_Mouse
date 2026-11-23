# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import socket
import unittest

from handmouse import offline_guard
from handmouse.offline_guard import NetworkBlocked


class OfflineGuardTests(unittest.TestCase):
    def setUp(self):
        offline_guard.reset_attempts()
        self.uninstall = offline_guard.install()

    def tearDown(self):
        self.uninstall()

    def test_connecting_is_refused_before_anything_is_sent(self):
        with self.assertRaises(NetworkBlocked):
            socket.create_connection(("192.0.2.1", 80), timeout=1)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        with self.assertRaises(NetworkBlocked):
            sock.connect(("192.0.2.1", 80))

    def test_name_lookups_are_refused(self):
        for call in (lambda: socket.getaddrinfo("example.com", 443), lambda: socket.gethostbyname("example.com")):
            with self.assertRaises(NetworkBlocked):
                call()

    def test_listening_is_refused(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        with self.assertRaises(NetworkBlocked):
            sock.bind(("127.0.0.1", 0))

    def test_udp_sending_is_refused(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        with self.assertRaises(NetworkBlocked):
            sock.sendto(b"x", ("192.0.2.1", 9))

    def test_attempts_are_recorded_with_the_calling_module(self):
        with self.assertRaises(NetworkBlocked):
            socket.getaddrinfo("example.com", 80)
        operations = [op for op, _ in offline_guard.blocked_attempts()]
        modules = [module for _, module in offline_guard.blocked_attempts()]
        self.assertEqual(operations, ["socket.getaddrinfo"])
        self.assertTrue(modules[0].startswith("tests"))

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "needs unix sockets")
    def test_local_pipes_stay_available(self):
        left, right = socket.socketpair()
        left.close()
        right.close()

    def test_uninstall_restores_normal_behaviour(self):
        self.uninstall()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))  # works again (a local bind, nothing leaves the machine)
        self.uninstall = offline_guard.install()


if __name__ == "__main__":
    unittest.main()
