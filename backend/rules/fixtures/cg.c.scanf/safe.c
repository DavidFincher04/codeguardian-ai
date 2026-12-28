/* Safe fixture for cg.c.scanf: read with fgets and parse separately. */
#include <stdio.h>

int main(void) {
    char name[16];
    if (fgets(name, sizeof(name), stdin) != NULL) {
        puts(name);
    }
    return 0;
}
