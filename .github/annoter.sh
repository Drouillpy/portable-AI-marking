#!/bin/bash
# Lance une commande ; si elle echoue, affiche les lignes utiles dans le resume public du test.
"$@" 2>&1 | tee /tmp/etape.txt
code=${PIPESTATUS[0]}
if [ "$code" != 0 ]; then
    { grep -E "^ECHEC" /tmp/etape.txt; echo "---"; tail -n 45 /tmp/etape.txt; } | cut -c1-400 \
        | perl -0pe 's/%/%25/g; s/\r/%0D/g; s/\n/%0A/g; s/^/::error::/; $_ .= "\n"'
fi
exit "$code"
