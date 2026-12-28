/* Safe fixture for cg.c.format-string: literal format string. */
#include <stdio.h>

void log_message(const char *user_input) {
    printf("%s", user_input);
}
