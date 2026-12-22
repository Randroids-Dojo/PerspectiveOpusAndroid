"""Exercise bundle promotion on a disposable Mac filesystem."""
import os
import select
import shutil
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path


class InstallMacApp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "Perspective Opus.app"
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.app = self.stage / self.dest.name
        self.make_app(self.app, "new")
        self.install = self.root / "install"
        # Inject failures at the exact syscall boundary in the test binary only.
        wrapper = self.root / "wrapper.c"
        wrapper.write_text(r"""
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <signal.h>
static int exchange(const char *a, const char *b, unsigned flags) {
    const char *fault = getenv("TEST_FAULT");
    if (fault && flags == RENAME_SWAP) {
        if (*fault == 'b') raise(SIGTERM);
        if (*fault == 'f') { errno = EIO; return -1; }
    }
    int rc = renamex_np(a, b, flags);
    if (fault && *fault == 'a' && rc == 0) raise(SIGTERM);
    return rc;
}
#define renamex_np exchange
#include "install_macos.c"
""")
        subprocess.run(["/usr/bin/xcrun", "clang", "-Wall", "-Wextra", "-Werror",
                        "-I", Path(__file__).resolve().parent, wrapper, "-o", self.install],
                       check=True)

    @staticmethod
    def make_app(path, name):
        path.mkdir()
        (path / "identity").write_text(name)

    def promote(self, fault=""):
        return subprocess.run([self.install, self.app, self.dest],
                              env=dict(os.environ, TEST_FAULT=fault),
                              stderr=subprocess.PIPE).returncode

    def test_first_install(self):
        self.assertEqual(self.promote(), 0)
        self.assertFalse(self.app.exists())
        self.assertEqual((self.dest / "identity").read_text(), "new")

    def test_swap_and_interruption(self):
        for fault, status, expected in [("before", -signal.SIGTERM, "old"),
                                        ("fail", 1, "old"),
                                        ("after", -signal.SIGTERM, "new"),
                                        ("", 0, "new")]:
            with self.subTest(fault=fault):
                self.make_app(self.dest, "old")
                self.assertEqual(self.promote(fault), status)
                shutil.rmtree(self.stage)  # Same cleanup as the shell's EXIT trap.
                self.assertEqual((self.dest / "identity").read_text(), expected)
                shutil.rmtree(self.dest)
                self.stage.mkdir()
                self.make_app(self.app, "new")

    def test_parent_cancellation_waits_for_install(self):
        # Exercise the build shell's EXIT cleanup and final call, without a Godot export.
        # A pipe holds the helper just before it starts the real atomic exchange.
        build = Path(__file__).with_name("build_macos.sh").read_text()
        setup = build[:build.index('"$godot" --headless')]
        promote = build[build.index('/usr/bin/xcrun clang'):].split("\n", 1)[1]
        tools = self.root / "tools"
        tools.mkdir()
        dest = self.root / "build/mac/PerspectiveOpus.app"
        dest.parent.mkdir(parents=True)
        self.make_app(dest, "old")
        helper = self.root / "wait-for-release"
        helper.write_text('#!/bin/bash\necho ready\nread -r go || exit 2\nexec "$INSTALLER" "$@"\n')
        helper.chmod(0o700)
        script = tools / "build_macos.sh"
        script.write_text(setup + """
mkdir "$app"
echo -n new > "$app/identity"
dest="$PWD/build/mac/PerspectiveOpus.app"
ln -s "$PWD/wait-for-release" "$stage/install"
""" + promote)
        with subprocess.Popen(["/bin/bash", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, env=dict(os.environ, INSTALLER=str(self.install))) as proc:
            self.assertTrue(select.select([proc.stdout], [], [], 5)[0], "installer did not start")
            self.assertEqual(proc.stdout.readline(), "ready\n")
            proc.send_signal(signal.SIGTERM)
            _, errors = proc.communicate("go\n", timeout=5)
        self.assertEqual(proc.returncode, 143, errors)
        self.assertEqual((dest / "identity").read_text(), "new")
        self.assertFalse(list(dest.parent.glob("check.*")))

    def test_symlink_is_never_swapped(self):
        unrelated = self.root / "other"
        self.make_app(unrelated, "safe")
        self.dest.symlink_to(unrelated)
        self.assertNotEqual(self.promote(), 0)
        self.assertTrue(self.dest.is_symlink())
        self.assertEqual((unrelated / "identity").read_text(), "safe")
        self.assertEqual((self.app / "identity").read_text(), "new")


if __name__ == "__main__":
    unittest.main()
