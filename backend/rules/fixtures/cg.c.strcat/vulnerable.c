/* Vulnerable fixture for cg.c.strcat. */
#include <string.h>

void append_suffix(char *dst, const char *suffix) {
    strcat(dst, suffix);
}
