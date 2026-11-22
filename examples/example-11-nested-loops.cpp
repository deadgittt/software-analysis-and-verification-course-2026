int check_nested_loops(int n, int limit) {
    int total = 0;
    for (int i = 0; i < n; i++) {
        if (i == 1) continue;
        int j = 0;
        while (j < limit) {
            j++;
            if (j == 2) continue;
            if (j == 4) break;
            total += i + j;
            if (total > 50) return total;
        }
        if (total > limit) break;
    }
    return total;
}
