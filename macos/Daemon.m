// Native background agent. Run the existing daemon in this process, not a child.
#import <AppKit/AppKit.h>
#include <dlfcn.h>

static int runDaemon(char *action) {
    @autoreleasepool {
        NSBundle *bundle = NSBundle.mainBundle;
        NSString *root = bundle.bundlePath.stringByDeletingLastPathComponent;
        NSString *python = [root stringByAppendingPathComponent:@".venv/bin/python3"];
        NSString *script = [root stringByAppendingPathComponent:@"netmaster_daemon.py"];
        NSString *library = [bundle objectForInfoDictionaryKey:@"NetMasterPythonLibrary"];
        if (!library.isAbsolutePath) return 3;
        void *handle = dlopen(library.fileSystemRepresentation, RTLD_NOW | RTLD_GLOBAL);
        if (!handle) return 4;
        int (*pythonMain)(int, char **) = dlsym(handle, "Py_BytesMain");
        if (!pythonMain) return 5;
        unsetenv("__PYVENV_LAUNCHER__");
        setenv("NETMASTER_DAEMON", "1", 1);
        char *args[] = {(char *)python.fileSystemRepresentation, "-E", "-s",
                        (char *)script.fileSystemRepresentation, action, NULL};
        return pythonMain(5, args);
    }
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 2) return 2;
        if (!strcmp(argv[1], "validate")) return runDaemon(argv[1]);
        if (strcmp(argv[1], "run")) return 2;
        // Keep the AppKit event loop responsive during blocking network checks.
        [NSApplication sharedApplication];
        NSThread *worker = [[NSThread alloc] initWithBlock:^{
            exit(runDaemon("run"));
        }];
        worker.stackSize = 8 * 1024 * 1024;
        [worker start];
        [NSApp run];
        return 0;
    }
}
