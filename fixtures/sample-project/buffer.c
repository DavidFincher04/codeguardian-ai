/* Intentionally unsafe C sample for CodeGuardian AI demos and tests.
 * Textbook memory-safety mistakes plus small functions suitable for CAG graphs.
 */

#include <stdio.h>
#include <string.h>

void copy_name(char *dst, const char *src) {
    strcpy(dst, src);
}

void read_line(char *buf) {
    gets(buf);
}

void format_path(char *out, const char *dir, const char *name) {
    sprintf(out, "%s/%s", dir, name);
}

static int weight(char c) {
    if (c == ';') {
        return 2;
    }
    if (c == '<') {
        return 1;
    }
    return 0;
}

int classify_buffer(const char *input, int length) {
    int score = 0;
    int i = 0;
    while (i < length) {
        char c = input[i];
        switch (c) {
        case ';':
            score = score + weight(c);
            break;
        case '<':
            score = score + 1;
            break;
        case '>':
            i += 1;
            continue;
        default:
            break;
        }
        i += 1;
    }
    if (score > 4) {
        return 2;
    }
    if (score > 0) {
        return 1;
    }
    return 0;
}

int cleanup_example(int fd, int failed) {
    if (failed) {
        goto cleanup;
    }
    return fd;
cleanup:
    return -1;
}
