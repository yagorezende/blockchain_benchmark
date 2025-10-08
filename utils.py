def load_bin_from_file(file_path):
    print(file_path)
    with open(file_path, 'r') as f:
        return f.read()


def colored_print(text, color):
    match color:
        case 'red':
            print(f'\033[91m{text}\033[0m')
        case 'green':
            print(f'\033[92m{text}\033[0m')
        case 'yellow':
            print(f'\033[93m{text}\033[0m')
        case 'blue':
            print(f'\033[94m{text}\033[0m')
        case 'purple':
            print(f'\033[95m{text}\033[0m')
        case 'cyan':
            print(f'\033[96m{text}\033[0m')
        case _:  # default
            print(f'\033[97m{text}\033[0m')


def print_status_bar(i, total):
    if i <= 0:
        return "100%"
    bar_length = total + 3  # Define the length of the status bar
    progress = i / total
    num_hashes = int(progress * bar_length)
    num_spaces = bar_length - num_hashes
    status_bar = f"|{'#' * num_hashes}{' ' * num_spaces}|"
    colored_print(status_bar, color='cyan')
