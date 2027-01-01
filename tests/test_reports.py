"""What people paste in bug reports: the words of installers, build scripts and test suites."""

import pytest

import build_modules
from pkgpls import hook
from pkgpls.distro import find_distro
from pkgpls.survey import errors_in, names_in, provider

# (what was pasted, the names, the package of the first on Debian 13)
SAID = [
    ("Checking availability of unzip... Missing!", ["bin:unzip"], "unzip"),
    ("jq: ok\nunzip: MISSING\n", ["bin:unzip"], "unzip"),
    (
        "Missing tools: x86_64-w64-mingw32-gcc cmake ninja. Install them first",
        ["bin:x86_64-w64-mingw32-gcc", "bin:cmake", "bin:ninja"],
        "gcc-mingw-w64-x86-64",
    ),
    ("Missing build tools: cmake, ninja\n", ["bin:cmake", "bin:ninja"], "cmake"),
    ("Missing dependency: cmake", ["bin:cmake"], "cmake"),
    ("ERROR: libsoxr not found\n", ["-lsoxr"], "libsoxr-dev"),
    ("ERROR: pip3 not found.\n", ["bin:pip3"], "python3-pip"),
    ("/usr/bin/wg-quick: line 32: resolvconf: command not found", ["bin:resolvconf"], "resolvconf"),
    (
        "the native sandbox failed its check (bwrap is not installed) and Docker is not reachable.",
        ["bin:bwrap"],
        "bubblewrap",
    ),
    (
        "tar (child): xz: Cannot exec: No such file or directory\n"
        "tar (child): Error is not recoverable: exiting now",
        ["bin:xz"],
        "xz-utils",
    ),
    (
        'process-wrapper-legacy.cc:80: "execvp(python3, ...)": No such file or directory',
        ["bin:python3"],
        "python3-minimal",
    ),
    ("Error: spawnSync git ENOENT", ["bin:git"], "git"),
    (
        "An error occurred trying to start process 'gofmt' with working directory '/src'."
        " No such file or directory",
        ["bin:gofmt"],
        "golang-go",
    ),
    ("Failed to find C compiler. Please specify via CC environment variable", ["bin:cc"], "gcc"),
    (
        "GStreamer element autoaudiosink not found. Please install it",
        ["gst:autoaudiosink"],
        "gstreamer1.0-plugins-good",
    ),
    (
        'main.qml:3:1: module "QtMultimedia" is not installed',
        ["qml:QtMultimedia", "qml5:QtMultimedia"],
        "qml6-module-qtmultimedia",
    ),
    (
        'Label.qml:38:1: module "QtQuick.Templates" plugin "qtquicktemplates2plugin" not found',
        ["qml:QtQuick.Templates", "qml5:QtQuick.Templates"],
        "qml6-module-qtquick-templates",
    ),
    (
        "GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: The name org.freedesktop.secrets"
        " was not provided by any .service files",
        ["dbus:org.freedesktop.secrets"],
        "gnome-keyring",
    ),
    (
        "Error! Your kernel headers for kernel 6.12.48+deb13-amd64 cannot be found at"
        " /lib/modules/6.12.48+deb13-amd64/build",
        ["kernel-headers"],
        "linux-headers-amd64",
    ),
    (
        "make: *** /lib/modules/6.8.0-90-generic/build: No such file or directory.  Stop.",
        ["kernel-headers"],
        "linux-headers-amd64",
    ),
    (
        "error setting certificate verify locations:\n  CAfile: /etc/ssl/certs/ca-certificates.crt",
        ["ca-certificates"],
        "ca-certificates",
    ),
    (
        "make[2]: *** No rule to make target `/usr/lib/x86_64-linux-gnu/libOpenCL.so', needed by"
        " `libregistration.so'.  Stop.",
        ["-lOpenCL"],
        "ocl-icd-opencl-dev",
    ),
    (
        "configure: error: package dependency requirement 'libgit2 >= 1.0' could not be satisfied.",
        ["libgit2.pc"],
        "libgit2-dev",
    ),
    (
        'an `Err` value: Command { command: "\\"pkg-config\\" \\"--libs\\" \\"--cflags\\"'
        ' \\"webkit2gtk-4.1\\" \\"webkit2gtk-4.1 >= 2.8\\"", cause: Os { code: 2, kind: NotFound',
        ["bin:pkg-config", "webkit2gtk-4.1.pc"],
        "pkgconf",
    ),
    (
        "Run-time dependency Boost found: NO (tried system)",
        ["boost/version.hpp"],
        "libboost-dev",
    ),
    (
        "configure: error: either specify a valid zlib installation with --with-zlib=DIR",
        ["zlib.h"],
        "zlib1g-dev",
    ),
    ("Exception: Cannot find libmpv at the usual places.", ["libmpv.so.2"], "libmpv2"),
    (
        "ImportError: The 'enchant' C library was not found and maybe needs to be installed.",
        ["libenchant-2.so.2"],
        "libenchant-2-2",
    ),
    (
        "Can't detect any appindicator library",
        ["libayatana-appindicator3.so.1"],
        "libayatana-appindicator3-1",
    ),
    (
        "The following required packages were not found:\n - gstreamer-1.0\n",
        ["gstreamer-1.0.pc"],
        "libgstreamer1.0-dev",
    ),
    (
        "./configure: line 5310: AX_BOOST_BASE: command not found",
        ["autoconf-archive"],
        "autoconf-archive",
    ),
    (
        'Dialog.qml:42:1: module "QtQuick.Controls" version 1.2 is not installed',
        ["qml:QtQuick.Controls", "qml5:QtQuick.Controls"],
        "qml6-module-qtquick-controls",
    ),
    (
        'Failed to open browser (error="exec: \\"xdg-open\\": executable file not found in $PATH"',
        ["bin:xdg-open"],
        "xdg-utils",
    ),
    ("/w/recipes/cpat/build: 6: make: not found", ["bin:make"], "make"),
    ("Command 'ps' required by nextflow to collect task metrics", ["bin:ps"], "procps"),
    ("OSError: PortAudio library not found", ["libportaudio.so.2"], "libportaudio2"),
    (
        "google/protobuf/descriptor.proto: File not found.",
        ["google/protobuf/descriptor.h"],
        "libprotobuf-dev",
    ),
    (
        "ERROR: Could not find a version that satisfies the requirement tkinter (from versions:",
        ["python:tkinter"],
        "python3.13-tk",
    ),
    (
        "Dependencies still missing after installer: libgomp1, libnuma1",
        ["package:libgomp1", "package:libnuma1"],
        "libgomp1",
    ),
    (
        "configure: error: cannot find the flags to link with Boost system",
        ["cmake:boost_system"],
        "libboost-system-dev",
    ),
    (  # Devel::CheckLib, for X11::Xlib 0.25
        "Can't link/include C library 'X11/Xlib.h', 'X11/Xutil.h', 'X11', aborting.",
        ["X11/Xlib.h", "X11/Xutil.h", "-lX11"],
        "libx11-dev",
    ),
    ("Could NOT find KF6Crash (missing: KF6Crash_DIR)", ["cmake:KF6Crash"], "libkf6crash-dev"),
    ("Could NOT find ECM (missing: ECM_DIR)", ["cmake:ECM"], "extra-cmake-modules"),
    ("Could NOT find JNI (missing: JAVA_INCLUDE_PATH)", ["cmake:JNI"], "default-jdk-headless"),
    (
        "libasound_module_pcm_pipewire.so: cannot open shared object file",
        ["-lasound_module_pcm_pipewire"],
        "pipewire-alsa",
    ),
    (
        "PHP Warning:  PHP Startup: Unable to load dynamic library 'pspell.so' (tried: /usr/lib",
        ["php:pspell"],
        "php8.4-pspell",
    ),
    # The build's own reason is cut out of the report, and the crate wraps one library
    (
        "error: failed to run custom build command for `openssl-sys v0.9.103`",
        ["package:libssl-dev"],
        "libssl-dev",
    ),
    # Only the message's own advice says what it is
    (
        "[FAIL] poppler headers: not found\nInstall: sudo apt-get install libpoppler-glib-dev",
        ["package:libpoppler-glib-dev"],
        "libpoppler-glib-dev",
    ),
    # As a log viewer copies it
    (
        "^[[0Klibfontconfig.so.1: cannot open shared object file: No such file or directory",
        ["libfontconfig.so.1"],
        "libfontconfig1",
    ),
    (
        "\x1b[31mlibfontconfig.so.1: cannot open shared object file\x1b[0m",
        ["libfontconfig.so.1"],
        "libfontconfig1",
    ),
]


@pytest.mark.parametrize(("text", "names", "package"), SAID)
def test_what_a_report_says_is_read_and_answered(text, names, package):
    assert names_in(text) == names
    assert provider(names[0], find_distro("debian:13")) == package
    assert hook.might_be_missing(text)


@pytest.mark.parametrize(
    "text",
    [
        "ls -la /etc/cvmfs/ownership/",
        'task: Failed to run task "lint": exit status 127',
        "Failed to run tests TestRunFailedError: Test run failed with code -2",
        # Not kernels of the distribution
        "Error! Your kernel headers for kernel 6.12.0 cannot be found.",
        "/lib/modules/6.6.87.2-microsoft-standard-WSL2/build: No such file or directory",
        "/lib/modules/6.12.48+deb13-cloud-amd64/build: No such file or directory",
        "bash: line 262: e: command not found",
        "bash: mapfile: command not found",
        ".env.example: line 9: -Xmx2g: command not found",
        "ERROR: file not found\n",
        "command not found\n",
        "page not found",
        "Missing dependency: flask",  # from PyPI
        "ERROR: Could not find a version that satisfies the requirement flask==99",
        "checking dynamic linker characteristics... (cached) GNU/Linux ld.so",
        # Built for Windows, and from the crate's own copy
        "E:\\src\\x\nerror: failed to run custom build command for `openssl-sys v0.9.1`",
        "openssl-src: failed to build OpenSSL from source\n"
        "error: failed to run custom build command for `openssl-sys v0.9.117`",
        # Its build needs more than one thing, and nothing says which
        "error: failed to run custom build command for `my-app v0.1.0`",
    ],
)
def test_what_no_package_brings_stays_unanswered(text):
    assert names_in(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "Missing tools: " + "a " * 200_000,
        "Missing tools: " * 30_000,
        "not found " * 60_000,
        "not found apt install " * 30_000,
        "trying to start process 'a' " * 20_000,
        '"pkg-config" "--libs" ' * 20_000,
        "^[[" * 200_000,
        "failed to run custom build command for `" * 20_000,
        "/lib/modules/" + "a" * 300_000,
        "No rule to make target '/" + "lib" * 100_000,
    ],
)
def test_hostile_reports_are_read_fast(text, takes_linear_time):
    assert takes_linear_time(lambda some: errors_in(some, probes=True), text, 3)


@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("usr/lib/x86_64-linux-gnu/qt6/qml/QtMultimedia/qmldir", "qml:QtMultimedia"),
        ("usr/lib64/qt6/qml/org/kde/kirigami/qmldir", "qml:org.kde.kirigami"),
        ("usr/lib/x86_64-linux-gnu/qt5/qml/QtQuick/Controls.2/qmldir", "qml5:QtQuick.Controls"),
        ("usr/lib/qt/qml/QtQuick.2/qmldir", "qml5:QtQuick"),
        (
            "usr/share/dbus-1/services/org.freedesktop.secrets.service",
            "dbus:org.freedesktop.secrets",
        ),
        ("usr/share/dbus-1/system-services/org.bluez.service", "dbus:org.bluez"),
        ("usr/lib/x86_64-linux-gnu/cmake/KF6Crash/KF6CrashConfig.cmake", "cmakepkg:kf6crash"),
        ("usr/share/ECM/cmake/ECMConfig.cmake", "cmakepkg:ecm"),
        ("usr/lib64/cmake/fmt/fmt-config.cmake", "cmakepkg:fmt"),
        ("usr/lib/cmake/boost_system-1.83.0/boost_system-config.cmake", "cmakepkg:boost_system"),
    ],
)
def test_modules_and_services_are_known_by_their_files(path, name):
    assert list(build_modules.names_of_file(path)) == [name]


def test_a_release_without_the_package_of_its_family_gets_no_answer():
    plugin = "-lasound_module_pcm_pipewire"
    assert provider(plugin, find_distro("ubuntu:24.04")) == "pipewire-alsa"
    assert provider(plugin, find_distro("ubuntu:22.04")) is None
    assert provider("bin:iptables", find_distro("fedora:45")) == "iptables-nft"
    assert provider("bin:iptables", find_distro("rhel:8")) == "iptables"


def test_a_copy_inside_another_program_is_not_where_cmake_looks():
    for path in (
        "usr/lib/x86_64-linux-gnu/cmake/sight/cppunitConfig.cmake",
        "usr/lib/python3/dist-packages/pybind11/share/cmake/pybind11/pybind11Config.cmake",
    ):
        assert list(build_modules.names_of_file(path)) == []


def test_a_cmake_name_is_not_taken_for_a_library_that_adds_lib_to_it():
    # ROS's serial is not Debian's libserial
    assert provider("cmake:serial", find_distro("debian:13")) is None
    assert provider("cmake:ALSA", find_distro("debian:13")) == "libasound2-dev"
    assert provider("cmake:MPG123", find_distro("debian:13")) == "libmpg123-dev"


def test_headers_inside_the_kernel_are_not_the_c_library_s():
    debian = find_distro("debian:13")
    assert provider("net/if.h", debian) == "libc6-dev"
    assert provider("net/gso.h", debian) is None  # another version of the kernel has it
    assert provider("linux/module.h", debian) == "linux-headers-amd64"
    assert provider("linux/if_link.h", debian) == "linux-libc-dev"
