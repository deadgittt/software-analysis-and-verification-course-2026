int check_switch(int x) {
    int result = 0;
    switch (x) {
        case 0:
        case 1:
            result = 10;
            break;
        case 2:
            result += 2;
        case 3:
            result += 3;
            break;
        default:
            result = -1;
    }
    return result;
}
