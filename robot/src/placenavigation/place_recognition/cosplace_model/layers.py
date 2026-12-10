# Luồng xử lý:
# Các lớp dùng trong nhánh aggregation của CosPlace: L2Norm → GeM → Flatten → Linear → L2Norm.
# GeM gom chiều không gian của feature map; Flatten bỏ hai chiều 1×1; L2Norm chuẩn hóa vector.

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.nn.parameter import Parameter


# Gom feature map theo trung bình lũy thừa p, chặn giá trị nhỏ bằng eps để tính ổn định.
def gem(x, p=torch.ones(1)*3, eps: float = 1e-6):
    return F.avg_pool2d(x.clamp(min=eps).pow(p), (x.size(-2), x.size(-1))).pow(1./p)


class GeM(nn.Module):
    # Tạo số mũ p có thể học và ngưỡng eps cho phép pooling GeM.
    def __init__(self, p=3, eps=1e-6):
        super().__init__()
        self.p = Parameter(torch.ones(1)*p)
        self.eps = eps

    # Áp dụng pooling GeM theo chiều cao/rộng, giữ tensor đầu ra dạng [batch, channels, 1, 1].
    def forward(self, x):
        return gem(x, p=self.p, eps=self.eps)

    # Hiển thị p và eps hiện tại để dễ kiểm tra cấu hình lớp pooling.
    def __repr__(self):
        return f"{self.__class__.__name__}(p={self.p.data.tolist()[0]:.4f}, eps={self.eps})"


class Flatten(torch.nn.Module):
    # Khởi tạo module bỏ hai chiều không gian sau pooling, không có tham số học.
    def __init__(self):
        super().__init__()

    # Kiểm tra feature map đã là 1×1 rồi chuyển [batch, channels, 1, 1] thành [batch, channels].
    def forward(self, x):
        assert x.shape[2] == x.shape[3] == 1, f"{x.shape[2]} != {x.shape[3]} != 1"
        return x[:, :, 0, 0]


class L2Norm(nn.Module):
    # Lưu chiều tensor cần chuẩn hóa L2, mặc định là chiều channels.
    def __init__(self, dim=1):
        super().__init__()
        self.dim = dim

    # Chuẩn hóa tensor theo chiều đã chọn để các vector có độ dài L2 bằng 1 khi khác 0.
    def forward(self, x):
        return F.normalize(x, p=2.0, dim=self.dim)
