/* Vulnerable fixture for cg.c.scanf. */
#include <stdio.h>

int main(void) {
    char name[16];
    scanf("%s", name);
    puts(name);
    return 0;
}
