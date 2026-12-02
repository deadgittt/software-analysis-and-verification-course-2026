int check_for(int n) {
    int total = 0;
    for (int i = 0; i < n; i++) {
        total += i;
        for (int j = 0; j < i; ++j) {
            total += j;
            if (j == i - 1) {
                break;
            }
        }
        total *= 2;
    }
    return total;
}
