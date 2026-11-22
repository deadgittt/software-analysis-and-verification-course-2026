int check_switch_no_default(int x) {
    int result = 5;
    switch (x) {
        case 1:
            result = 10;
            break;
        case 2:
            result += 2;
    }
    return result;
}
