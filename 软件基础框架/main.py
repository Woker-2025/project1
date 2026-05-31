

import threading
import time
import matplotlib.pyplot as plt
import queue

from config import CONFIG
from data_source import SimulatedDataSource, STM32DataSource
from data_buffer import DataBuffer
from storage import CSVStorage
from display import RealtimeDisplay


def acquisition_loop(data_source, data_buffer, stop_flag):
    """采集线程主循环"""
    print('采集线程启动')

    while not stop_flag.is_set():
        try:
            data_block,timestamp=data_source.read_chunk()
            data_buffer.put(data=data_block,timestamp=timestamp)
        except Exception as e:
            print(f"线程采集错误{e}")
            time.sleep(0.01)#让当前线程暂停0.01秒



def on_window_close(stop_flag):
    """窗口关闭回调"""
    print("\n[主程序] 窗口关闭，正在停止...")
    stop_flag.set()

def cleanup(data_source, data_buffer, csv_storage, acq_thread, stop_flag):
    """清理资源"""
    print('[主程序] 开始清理...')

    #停止采集
    stop_flag.set()
    if acq_thread.is_alive():#检查线程是否还在运行
        acq_thread.join(timeout=2)#等待2秒，如果线程结束了就退出，没有则继续运行下面的代码

    #清空缓冲区并且讲剩余数据写入CSV
    if csv_storage and csv_storage.is_open():#检查对象是否存在并且文件是否打开
        chunks=data_buffer.get_all()#取出所以积压的数据块
        for chunk in chunks:
            csv_storage.write_chunk(chunk.data,chunk.timestamp)#将数据和时间戳写进csv文件
        print(f"[主程序] 缓冲区剩余 {len(chunks)} 块已写入")

    #关闭数据源
    try:
        data_source.close()
    except:
        pass

    #关闭csv
    if csv_storage:
        csv_storage.close()
    print("[主程序] 清理完成")

def main():
    """主函数"""
    print("=" * 40)
    print("  实时数据采集系统")
    print("=" * 40)

    #读取配置
    acq_cfg=CONFIG['acquisition']
    print(f"采样率: {acq_cfg['fs']}Hz | 数据块: {acq_cfg['chunk_size']}点")

    # 2. 创建数据源（根据配置选择仿真或STM32）
    source_type = CONFIG['acquisition']['data_source_type']

    if source_type == 'stm32':
        data_source = STM32DataSource()
    else:
        data_source = SimulatedDataSource()

    #创建缓冲区
    data_buffer = DataBuffer()

    #创建CSV存储
    csv_storage = CSVStorage()

    #打开资源
    csv_storage.open()
    data_source.open()

    #创建显示
    display=RealtimeDisplay(config=CONFIG,
                            data_buffer=data_buffer)
    display.set_csv_storage(csv_storage)

    #绑定窗口关闭事件(当窗口关闭的时候自动停止采集线程)
    stop_flag=threading.Event()
    display.fig.canvas.mpl_connect('close_event',
                                   lambda evt:on_window_close(stop_flag))

    #启动采集线程
    acq_thread = threading.Thread(target=acquisition_loop,
                                  args=(data_source, data_buffer, stop_flag),
                                  daemon=True)#设置为守护线程，主程序结束的时候守护线程也会结束
    acq_thread.start()

    #显示窗口（阻塞）

    display.start()

    acq_thread.join()

    cleanup(data_source, data_buffer, csv_storage, acq_thread, stop_flag)

    print("[主程序] 退出")


if __name__ == "__main__":
    main()