/* Vulnerable fixture for cg.c.popen. */
#include <stdio.h>

FILE *open_report(const char *report_name) {
    return popen(report_name, "r");
}
