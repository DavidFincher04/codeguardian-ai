/* Vulnerable fixture for cg.c.gets. */
#include <stdio.h>

int main(void) {
    char buf[16];
    gets(buf);
    puts(buf);
    return 0;
}
