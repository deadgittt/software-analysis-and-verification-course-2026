int check_switch_in_loop(int n) {
    int total = 0;
    for (int i = 0; i < n; i++) {
        switch (i % 4) {
            case 0:
                continue; // перейти к i++
            case 1:
                total += 10;
                break; // выйти только из switch
            case 2:
                total += 2;
            default:
                total++;
        }
        total += 100;
    }
    return total;
}
