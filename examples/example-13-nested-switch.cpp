int check_nested_switch(int x, int y) {
    int result = 0;
    switch (x) {
        case 1:
            switch (y) {
                case 0:
                    result = 10;
                    break;
                default:
                    result = 20;
            }
            result++;
            break;
        default:
            result = -1;
    }
    return result;
}
