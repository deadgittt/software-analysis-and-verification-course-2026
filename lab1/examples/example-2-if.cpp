int check_if(int x) {
    int &y = x;
    {
        int x = 0;
        {
            int x = 5;
        }
        return x;
    }
}