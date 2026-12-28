/* Clean C sample for CodeGuardian AI negative cases and demos. */

#include <stddef.h>
#include <string.h>

int clamp_int(int value, int low, int high) {
    if (value < low) {
        return low;
    }
    if (value > high) {
        return high;
    }
    return value;
}

size_t bounded_copy(char *dst, size_t dst_size, const char *src) {
    size_t len;
    if (dst_size == 0) {
        return 0;
    }
    len = strnlen(src, dst_size - 1);
    memcpy(dst, src, len);
    dst[len] = '\0';
    return len;
}

int count_down(int start) {
    int steps = 0;
    while (start > 0) {
        start -= 1;
        steps += 1;
    }
    return steps;
}
