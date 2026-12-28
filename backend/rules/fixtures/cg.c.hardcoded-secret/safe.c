/* Safe fixture for cg.c.hardcoded-secret: read the secret from the environment. */
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    const char *api_secret = getenv("CG_API_SECRET");
    if (api_secret != NULL) {
        printf("length=%zu\n", strlen(api_secret));
    }
    return 0;
}
