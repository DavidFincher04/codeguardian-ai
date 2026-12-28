/* Safe fixture for cg.c.popen: fixed command string. */
#include <stdio.h>

FILE *open_date(void) {
    return popen("date", "r");
}
