/* Safe fixture for cg.c.strcat: strncat limits appended characters. */
#include <string.h>

void append_suffix(char *dst, size_t cap, const char *suffix) {
    if (cap > strlen(dst)) {
        strncat(dst, suffix, cap - strlen(dst) - 1);
    }
}
