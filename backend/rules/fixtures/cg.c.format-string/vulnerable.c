/* Vulnerable fixture for cg.c.format-string. */
#include <stdio.h>

void log_message(const char *user_input) {
    printf(user_input);
}
