int check_do_while(int n) {
    int x = 0;
    do {
        x++;
        if (x == 2) {
            continue;
        }
        if (x == 5) {
            break;
        }
    } while (x < n);
    return x;
}
