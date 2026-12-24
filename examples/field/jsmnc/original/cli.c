/* Usage: cli [N|null] < json : parse with N tokens (default 128), or count only. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "jsmn.h"

static char buf[1 << 20];

int main(int argc, char **argv) {
  const char *arg = argc > 1 ? argv[1] : "128";
  int count_only = strcmp(arg, "null") == 0;
  unsigned n = count_only ? 0 : (unsigned)atoi(arg);
  jsmntok_t *tok = calloc(n + 1, sizeof *tok);
  size_t len = fread(buf, 1, sizeof buf, stdin);
  jsmn_parser p;
  unsigned i;
  jsmn_init(&p);
  int r = jsmn_parse(&p, buf, len, count_only ? NULL : tok, n);
  printf("r=%d pos=%u toknext=%u toksuper=%d\n", r, p.pos, p.toknext, p.toksuper);
  for (i = 0; i < p.toknext; i++)
    printf("%d %d %d %d\n", (int)tok[i].type, tok[i].start, tok[i].end, tok[i].size);
  return 0;
}
