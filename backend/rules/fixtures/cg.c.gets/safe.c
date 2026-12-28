/* Safe fixture for cg.c.gets: fgets respects the buffer size. */
#include <stdio.h>

int main(void) {
    char buf[16];
    if (fgets(buf, sizeof(buf), stdin) != NULL) {
        puts(buf);
    }
    return 0;
}
