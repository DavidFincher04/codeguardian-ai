/* Vulnerable fixture for cg.c.hardcoded-secret. */
#include <stdio.h>
#include <string.h>

static const char *API_SECRET = "sk-demo-0123456789abcdef";

int main(void) {
    printf("length=%zu\n", strlen(API_SECRET));
    return 0;
}
