"""Read BGR frames and ordered numeric image sequences for navigation."""

from pathlib import Path


# Liệt kê ảnh có tên số và sắp theo chỉ số để giữ đúng thứ tự tuyến đường.
def image_paths(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("Không thấy thư mục ảnh: " + str(directory))
    paths = [path for path in directory.iterdir()
             if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png")]
    if not paths:
        raise ValueError("Thư mục không có ảnh: " + str(directory))
    try:
        paths.sort(key=lambda path: int(path.stem))
    except ValueError:
        raise ValueError("Tên ảnh phải là số để giữ đúng thứ tự tuyến.")
    indices = [int(path.stem) for path in paths]
    if indices[0] < 0 or len(set(indices)) != len(indices):
        raise ValueError("Chỉ số ảnh phải không âm và không trùng nhau.")
    return paths


# Đọc ảnh từ đĩa thành mảng BGR bằng OpenCV; báo lỗi nếu không đọc được.
def read_frame(path):
    import cv2

    frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Không đọc được ảnh: " + str(path))
    return frame
