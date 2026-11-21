int check_for(int n) {
    int total = 0;
    for (int i = 0; i < n; i++) {
        if (i == 2) {
            continue;
        }
        if (i == 5) {
            break;
        }
        total += i;
    }
    return total;
}
