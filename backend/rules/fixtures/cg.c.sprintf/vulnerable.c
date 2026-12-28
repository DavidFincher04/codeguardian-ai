/* Vulnerable fixture for cg.c.sprintf. */
#include <stdio.h>

void build_path(char *out, const char *dir, const char *name) {
    sprintf(out, "%s/%s", dir, name);
}
