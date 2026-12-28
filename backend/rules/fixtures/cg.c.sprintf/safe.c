/* Safe fixture for cg.c.sprintf: snprintf is given the buffer size. */
#include <stdio.h>

void build_path(char *out, size_t cap, const char *dir, const char *name) {
    snprintf(out, cap, "%s/%s", dir, name);
}
