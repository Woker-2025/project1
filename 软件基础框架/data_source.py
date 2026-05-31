from abc import ABC, abstractmethod
from config import CONFIG
import numpy as np
import serial
from scipy import signal
import struct
import time
class DataSource(ABC):
    fs=None
    chunk_size=None
    adc_bits=None

    @abstractmethod
    def open(self):
        pass

    @abstractmethod
    def close(self):
        pass

    @abstractmethod
    def read_chunk(self):
        pass

    @abstractmethod
    def is_open(self):
        pass

class SimulatedDataSource(DataSource):
    def __init__(self):
        self.fs = CONFIG["acquisition"]["fs"]  # 采样率，每一秒对数据的采集数量
        self.chunk_size =CONFIG["acquisition"]["chunk_size"]  # 数据块大小
        self.dc_offset =CONFIG["simulation"]["dc_offset"]  # 直流偏置
        self.signal_type =CONFIG["simulation"]["signal_type"]  # 信号类型
        self.signal_freq =CONFIG["simulation"]["signal_freq"]  # 信号频率
        self.signal_amplitude =CONFIG["simulation"]["signal_amplitude"]  # 信号幅度
        self.data_format =CONFIG["storage"]["data_format"]

        # 各类噪声参数
        self.noise_std =CONFIG["simulation"]["noise_std"]  # 随机噪声标准差
        self.powerline_50hz_amplitude =CONFIG["simulation"]["powerline_50hz_amplitude"]  # 工频干扰
        self.powerline_harmonics =CONFIG["simulation"]["powerline_harmonics"]  # 谐波
        self.impulse_probability =CONFIG["simulation"]["impulse_probability"]  # 脉冲概率
        self.impulse_amplitude =CONFIG["simulation"]["impulse_amplitude"]  # 脉冲幅度
        self.drift_rate =CONFIG["simulation"]["drift_rate"]

        self.sample_counter = 0  # 当前时间计数器（已采样点数）
        self.drift_offset = 0  # 当前漂移值

        # 随机数种子（保证可重现性）
        np.random.seed(42)

        # 状态标志
        self._is_open = False

    def open(self):
        self._is_open = True
        self.sample_counter = 0  # 重置采样计数器
        self.drift_offset = 0  # 重置漂移
        print("仿真数据源已打开")

    def close(self):
        self._is_open = False

    def is_open(self):
        return self._is_open

    def read_chunk(self):
        """读取一个数据块，按完整信号生成流程"""
        if not self._is_open:
            raise RuntimeError("数据源未打开")

        # ========== 第一步：生成时间轴 ==========
        t = np.arange(self.chunk_size) / self.fs#数据块内的相对时间（chunk_size表示一共多少个数据块，fs表示每一秒的采集数据块个数）
        t = t + self.sample_counter / self.fs#数据块内的绝对时间（sample_counter表示现在已经经过的数据块的个数）

        # ========== 第二步：生成目标信号 ==========
        if self.signal_type == "sine":
            # 正弦波
            raw_signal = self.signal_amplitude * np.sin(2 * np.pi * self.signal_freq * t)

        elif self.signal_type == "dc":
            # 纯直流（信号为0）
            raw_signal = np.zeros(self.chunk_size)

        elif self.signal_type == "pulse":
            # 随机脉冲序列（高斯脉冲）
            raw_signal = self._generate_pulse_sequence(t)

        elif self.signal_type == "sweep":
            # 频率扫描信号
            raw_signal = self._generate_sweep_signal(t)

        else:
            raw_signal = np.zeros(self.chunk_size)

        # ========== 第三步：叠加直流偏置 ==========
        signal_with_dc = raw_signal + self.dc_offset#因为ADC的读取不能读取负数，加上ADC的中点值2048

        # ========== 第四步：叠加各类噪声（按物理顺序） ==========
        # 4.1 白噪声
        white_noise = np.random.normal(0, self.noise_std, self.chunk_size)#标准差为noise_std,生成chunk_size个噪声点
        signal_with_noise = signal_with_dc + white_noise

        # 4.2 工频干扰（50Hz + 谐波）
        powerline = self._generate_powerline_interference(t)
        signal_with_noise += powerline

        # 4.4 脉冲干扰（随机位置叠加尖峰）
        impulse_noise = self._generate_impulse_noise(self.chunk_size)
        signal_with_noise += impulse_noise

        # 4.5 基线漂移
        drift = self._generate_baseline_drift(t)
        signal_with_noise += drift

        # ========== 第五步：ADC量化（可选） ==========
        if self.data_format == "adc_code":
            # 量化到ADC码值（假设12位ADC，范围0-4095）
            adc_code = np.round(signal_with_noise).astype(np.int32)
            adc_code = np.clip(adc_code, 0, 4095)
            output_data = adc_code.astype(np.uint16)
        else:
            # 保存电压值（浮点数）
            output_data = signal_with_noise.astype(np.float32)

        # ========== 第六步：更新内部时间 ==========
        start_time = self.sample_counter / self.fs
        self.sample_counter += self.chunk_size

        return output_data, start_time


    # ========== 辅助方法 ==========

    def _generate_pulse_sequence(self, t):
        """生成随机脉冲序列（高斯脉冲）"""
        pulse_sequence = np.zeros(len(t))

        # 脉冲发生概率
        pulse_prob = 0.01  # 每个采样点1%概率
        pulse_width = 0.01  # 脉冲宽度（秒）
        pulse_samples = int(pulse_width * self.fs)

        for i in range(len(t)):
            if np.random.random() < pulse_prob:
                # 高斯脉冲
                pulse = np.exp(-((t - t[i]) / (pulse_width / 3)) ** 2)
                pulse_sequence += pulse

        return pulse_sequence * self.signal_amplitude


    def _generate_sweep_signal(self, t):
        """生成频率扫描信号"""
        # 从 start_freq 扫描到 end_freq
        start_freq = getattr(self, 'sweep_start_freq', 1)
        end_freq = getattr(self, 'sweep_end_freq', 100)

        # 瞬时频率线性变化
        inst_freq = start_freq + (end_freq - start_freq) * t / t[-1]

        # 计算相位
        phase = 2 * np.pi * np.cumsum(inst_freq) / self.fs
        sweep_signal = self.signal_amplitude * np.sin(phase)

        return sweep_signal


    def _generate_powerline_interference(self, t):
        """生成工频干扰（50Hz + 谐波）"""
        interference = self.powerline_50hz_amplitude * np.sin(2 * np.pi * 50 * t)

        for harmonic_freq in self.powerline_harmonics:
            harmonic_amp = self.powerline_50hz_amplitude / (harmonic_freq // 50)
            interference += harmonic_amp * np.sin(2 * np.pi * harmonic_freq * t)

        return interference


    def _generate_impulse_noise(self, n_samples):
        """生成脉冲干扰（随机位置叠加尖峰）"""
        impulse = np.zeros(n_samples)

        for i in range(n_samples):
            if np.random.random() < self.impulse_probability:
                impulse[i] = self.impulse_amplitude

        return impulse


    def _generate_baseline_drift(self, t):
        """生成基线漂移（极低频正弦波）"""
        drift_freq = 0.1  # 0.1Hz 漂移
        drift_amplitude = self.dc_offset * 0.05  # 直流偏置的5%

        drift_signal = drift_amplitude * np.sin(2 * np.pi * drift_freq * t)

        # 可选：添加随机游走
        if hasattr(self, 'enable_random_walk') and self.enable_random_walk:
            random_walk = np.cumsum(np.random.normal(0, 0.1, len(t)))
            drift_signal += random_walk * 0.01

        return drift_signal

class STM32DataSource(DataSource):
    '''stm32数据源串口传输数据'''
    def __init__(self):
        self.chunk_size=CONFIG["acquisition"]['chunk_size']
        self.baudrate = CONFIG["acquisition"]['baudrate']
        self.port = CONFIG["acquisition"]['port']
        self.fs = CONFIG["acquisition"]['fs']

        self._is_open = False
        self.sample_counter = 0

    def open(self):
        # 打开串口
        self.ser = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            bytesize=self.EIGHBITS,  # 表示数据位8位
            parity=self.PARITY_NONE,  # 表示无校验
            stopbits=serial.STOPBITS_ONE,  # 停止位1位
            timeout=1  # 超过时间，如果1秒没有读到数据就返回已读的部分
        )

        if self.ser.is_open:
            self._is_open = True
            print(f"STM32 串口已打开: {self.port}, 波特率={self.baudrate}")
        else:
            raise RuntimeError(f"无法打开串口: {self.port}")

    def close(self):
        if self._is_open:
            self.ser.close()
            self._is_open = False
            print("STM32 串口已关闭")

    def is_open(self):
        return self._is_open

    def read_chunk(self):
        return 0