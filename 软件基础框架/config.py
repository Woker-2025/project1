CONFIG= {

    #数据采集参数
    "acquisition": {
        "fs": 1000,#采样率
        "chunk_size": 32,#数据块大小
        "adc_bits": 24,#ADC分辨率
        "vref": 3.3,#ADC参考电压
        "n_channels":"one",#采集通道数


        'data_source_type':"simulated",

        #串口调用参数
        "port":"COM3",#串口号
        "baudrate":115200#波特率
    },


    #仿真信号参数
    "simulation": {
        "dc_offset": 2048,#直流电平
        "signal_type": "sine",#信号类型
        "signal_freq": 10,#信号频率
        "signal_amplitude": 10,#信号幅度
        "noise_std": 20,#白噪声标准差
        "powerline_50hz_amplitude": 50,#工频干扰幅度
        "powerline_harmonics": [100, 150],#工频谐波幅度
        "impulse_probability": 0.001,#脉冲干扰概率
        "impulse_amplitude": 200,#脉冲干扰幅度
        "drift_rate": 0.01,#温度漂移速率
    },


    #数据缓冲区参数
    "buffer": {
        "max_size": 100,#缓冲区最大容量
        "overflow_policy": "discard_oldest",#溢出策略
    },


    #实时显示参数
    "display": {
        "window_seconds": 5,#显示窗口时间长度
        "refresh_rate": 60,#刷新率
        "y_range": "auto",#Y轴范围模式
        "show_spectrum": False,#是否显示FFT频谱
    },


    #csv存储参数
    "storage": {
        "save_dir": "data",#存储目录
        'filename_pattern': 'data',
        "write_header": True,#是否写入文件头
        "flush_interval": 1000,#缓冲写入大小
        "data_format": "adc_code",#数据格式
        "experiment_name":"数据采集实验"
    },
    #系统运行参数
    "system": {
        "source_mode": "simulation",#数据源模式
        "run_mode": "continuous",#运行模式
        "duration": 60,#定时停止时长
        "log_level": "INFO",#日志级别
    }
}