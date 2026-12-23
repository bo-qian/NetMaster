// Native background agent. Run the existing daemon in this process, not a child.
#import <AppKit/AppKit.h>
#include <dlfcn.h>

#include "Daemon.h"

int runDaemon(int eventFD) {
    @autoreleasepool {
        NSBundle *bundle = NSBundle.mainBundle;
        BOOL validating = eventFD < 0;
        NSString *root = validating ? bundle.bundlePath.stringByDeletingLastPathComponent :
            [NSHomeDirectory() stringByAppendingPathComponent:@".netmaster"];
        NSString *python = [root stringByAppendingPathComponent:@".venv/bin/python3"];
        NSString *script = [root stringByAppendingPathComponent:@"netmaster_daemon.py"];
        NSString *library = [bundle objectForInfoDictionaryKey:@"NetMasterPythonLibrary"];
        if ([library isEqualToString:@"bundled"]) {
            NSString *runtime = [bundle.resourcePath stringByAppendingPathComponent:@"runtime"];
            python = [runtime stringByAppendingPathComponent:@"bin/python3.12"];
            library = [runtime stringByAppendingPathComponent:@"lib/libpython3.12.dylib"];
        }
        if (!library.isAbsolutePath) return 3;
        void *handle = dlopen(library.fileSystemRepresentation, RTLD_NOW | RTLD_GLOBAL);
        if (!handle) return 4;
        int (*pythonMain)(int, char **) = dlsym(handle, "Py_BytesMain");
        if (!pythonMain) return 5;
        unsetenv("__PYVENV_LAUNCHER__");
        setenv("NETMASTER_DAEMON", "1", 1);
        char fd[32];
        snprintf(fd, sizeof(fd), "%d", eventFD);
        char *args[] = {(char *)python.fileSystemRepresentation, "-B", "-E", "-s",
                        (char *)script.fileSystemRepresentation, validating ? "validate" : "run", fd, NULL};
        return pythonMain(7, args);
    }
}
