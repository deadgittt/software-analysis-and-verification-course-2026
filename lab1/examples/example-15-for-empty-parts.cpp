int check_for_empty_parts(int n) {
    int i = 0, total = 0;
    for (; i < n;) {
        i++;
        if (i == 2) continue;
        total += i;
    }
    for (;;) {
        if (total >= n) break;
        total++;
    }
    return total;
}
