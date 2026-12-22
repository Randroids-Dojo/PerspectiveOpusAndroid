// Replace the entire verified bundle in one filesystem operation. Only a
// successful swap puts the previous app under the build script's EXIT trap.
#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "Expected a staged app and its destination.\n");
        return 2;
    }

    struct stat st;
    if (lstat(argv[1], &st) || !S_ISDIR(st.st_mode)) {
        fprintf(stderr, "Missing staged app directory.\n");
        return 1;
    }
    unsigned int flags = RENAME_EXCL;
    if (lstat(argv[2], &st) == 0) {
        if (!S_ISDIR(st.st_mode)) {
            fprintf(stderr, "Refusing to replace a link or file.\n");
            return 1;
        }
        flags = RENAME_SWAP;
    } else if (errno != ENOENT) {
        perror("Cannot inspect local build");
        return 1;
    }
    // Concurrent installs either exchange two complete directories or fail
    // the exclusive first install. Never fall back to two separate moves.
    if (renamex_np(argv[1], argv[2], flags) != 0) {
        perror("Cannot install verified app");
        return 1;
    }
    return 0;
}
