import os
import csv
import time
from datetime import datetime
import numpy as np
from config import CONFIG
class CSVStorage:
    '''CSV数据存储器，用于持续写入采集数据'''
    def __init__(self):
        self.save_dir=CONFIG['storage']["save_dir"]
        self.filename_pattern=CONFIG['storage']["filename_pattern"]
        self.fs=CONFIG['acquisition']["fs"]
        self.write_header=CONFIG['storage']["write_header"]
        self.adc_bits=CONFIG['acquisition']["adc_bits"]
        self.vref=CONFIG['acquisition']["vref"]
        self.experiment_name=CONFIG['storage']["experiment_name"]

        #内部状态
        self._file=None
        self._csv_writer=None
        self._is_open=False
        self._row_count=0
        self._start_time=None
        self._byte_count = 0
        self._filename=None
        self._filepath=None

    def open(self,filename=None):
        '''创建并写入文件头，filename位自定义文件名，如果为None则自动生成'''
        if self._is_open:#如果数据源是打开的就关闭
            self.close()

        os.makedirs(self.save_dir,exist_ok=True)#exist_ok表示如果目录已存在不报错

        if filename is None:
            timestamp_str=datetime.now().strftime("%Y%m%d_%H%M%S")
            self._filename = f"{self.filename_pattern}_{timestamp_str}_fs{self.fs}Hz.csv"

        else:
            if not filename.endswith('.csv'):
                filename+='.csv'
            self._filename = filename
        self._filepath=os.path.join(self.save_dir,self._filename)

        try:
            #打开文件
            self._file=open(self._filepath,'w',newline='',encoding="utf-8")
            self._csv_writer=csv.writer(self._file)

            self._is_open=True
            self._row_count=0
            self._start_time=time.time()

            #写入文件头注释
            if self.write_header:
                self._write_file_header()

            print(f'CSV文件已创建：{self._filepath}')
        except Exception as e:
            self._is_open=False
            raise RuntimeError(f'无法创建文件{self._filepath}：{e}')

    def _write_file_header(self):
        """写入文件头注释（以 # 开头）"""
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 写入注释行（使用 writerow 确保正确处理逗号和引号）
        self._csv_writer.writerow([f"# {self.experiment_name}"])
        self._csv_writer.writerow([f"# 采集时间: {timestamp_str}"])
        self._csv_writer.writerow([f"# 采样率: {self.fs} Hz"])
        self._csv_writer.writerow([f"# ADC位数: {self.adc_bits} bit"])
        self._csv_writer.writerow([f"# 参考电压: {self.vref} V"])
        self._csv_writer.writerow([f"# 数据格式: timestamp, adc_code"])

        # 写入列标题
        self._csv_writer.writerow(["timestamp", "adc_code"])

        # 更新字节计数（估算）
        self._file.flush()#将内部缓冲区的数据立即写入磁盘
        self._byte_count = self._file.tell()#返回文件指针当前的位置

    def write_chunk(self, data, timestamp):
        """
        写入一个数据块

        参数:
            data: 一维 numpy 数组，采样数据
            timestamp: 该数据块的起始时间（秒）

        返回:
            int: 写入的行数
        """
        if not self._is_open:
            raise RuntimeError("文件未打开，请先调用 open()")

        if data is None or len(data) == 0:
            return 0

        # 确保 data 是一维数组
        if isinstance(data, np.ndarray):
            data_flat = data.flatten()#将多维数组转为一维数组
        else:
            data_flat = np.array(data).flatten()#先转维numpy再转为一维

        n_samples = len(data_flat)#总共要写多少个点
        rows_written = 0#成功写入了多少行

        try:
            # 逐点写入
            for i in range(n_samples):
                # 计算时间戳（6位小数精度）
                timestamp_i = timestamp + i / self.fs

                # 获取采样值（整数）
                adc_value = int(data_flat[i])

                # 写入一行：timestamp, adc_code
                self._csv_writer.writerow([
                    f"{timestamp_i:.6f}",  # 6位小数
                    str(adc_value)  # 整数
                ])#这里写入timestam和adc_value

                rows_written += 1

            # 更新计数
            self._row_count += rows_written

            # 简单版本：每次写入后立即刷盘，确保数据安全
            self._file.flush()#立即写入
            self._byte_count = self._file.tell()#记录当前字节数

        except OSError as e:
            # 磁盘空间不足或其他IO错误
            print(f"警告: 写入数据时出错 - {e}")
            print(f"已成功写入 {rows_written} 行，尝试保留已写入的数据")
            self._file.flush()

        except Exception as e:
            print(f"警告: 写入数据时发生未知错误 - {e}")

        return rows_written

#添加注释，这个注释是用户自己写入的
    def write_comment(self, comment):
        """
                写入实验标记/注释

                参数:
                    comment: 注释文本
                """
        if not self._is_open:
            print("警告: 文件未打开，无法写入注释")
            return

        try:
            # 确保注释以 # 开头
            if not comment.startswith('#'):
                comment = f"# {comment}"

            # 添加时间戳
            elapsed = time.time() - self._start_time
            comment_with_time = f"{comment} [T+{elapsed:.1f}s]"

            self._csv_writer.writerow([comment_with_time])
            self._file.flush()
            self._byte_count = self._file.tell()

        except Exception as e:
            print(f"警告: 写入注释时出错 - {e}")

    def flush(self):
        """强制将缓冲区数据写入磁盘"""
        if self._is_open and self._file:
            try:
                self._file.flush()#立即写入
                self._byte_count = self._file.tell()
            except Exception as e:
                print(f"警告: 刷新文件缓冲区时出错 - {e}")

    def close(self):
        """关闭文件，确保所有数据落盘"""
        if not self._is_open:
            return

        try:
            # 写入结束标记
            elapsed = time.time() - self._start_time#总时间
            self._csv_writer.writerow([f"# 采集结束"])
            self._csv_writer.writerow([f"# 总采集时间: {elapsed:.1f} 秒"])
            self._csv_writer.writerow([f"# 总数据行数: {self._row_count}"])

            # 强制刷盘
            self._file.flush()

            # 获取文件大小
            file_size = os.path.getsize(self._filepath)

            # 关闭文件
            self._file.close()

            # 打印统计信息
            print(f"\n=== CSV 存储统计 ===")
            print(f"文件: {self._filepath}")
            print(f"数据行数: {self._row_count}")
            print(f"文件大小: {self._format_size(file_size)}")
            print(f"采集时长: {elapsed:.1f} 秒")
            print(f"==================\n")

        except Exception as e:
            print(f"警告: 关闭文件时出错 - {e}")
            # 强制关闭（即使出错也要关闭）
            try:
                if self._file:
                    self._file.close()
            except:
                pass
        finally:
            self._is_open = False
            self._file = None
            self._csv_writer = None

    def is_open(self):
        """返回文件是否打开"""
        return self._is_open

    @property
    def row_count(self):
        """已写入的数据行数（不包括注释和表头）"""
        return self._row_count

    @property
    def bytes_written(self):
        """已写入的字节数"""
        if self._is_open and self._file:
            self._byte_count = self._file.tell()
        return self._byte_count

    @property
    def filename(self):
        """返回文件名"""
        return self._filename

    @property
    def filepath(self):
        """返回完整文件路径"""
        return self._filepath

    @property
    def elapsed_time(self):
        """返回已采集的时间（秒）"""
        if self._start_time:
            return time.time() - self._start_time
        return 0.0

    def get_status(self):
        """获取存储状态信息"""
        return {
            "is_open": self._is_open,
            "filename": self._filename,
            "filepath": self._filepath,
            "row_count": self._row_count,
            "bytes_written": self.bytes_written,
            "elapsed_time": self.elapsed_time,
            "save_dir": self.save_dir
        }

    def _format_size(self, size_bytes):
        """格式化文件大小显示"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"

    def __del__(self):
        """析构函数：尝试安全关闭文件"""
        if hasattr(self, '_is_open') and  self._is_open:
            try:
                self.close()
            except:
                pass

    def __enter__(self):
        """上下文管理器入口"""
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口：自动关闭文件"""
        self.close()
        return False


