/* Vulnerable fixture for cg.c.system. */
#include <stdlib.h>

void ping_host(const char *host) {
    system(host);
}
