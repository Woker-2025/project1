import queue
import threading
import numpy as np
import time
from collections import namedtuple
from config import CONFIG

#定义数据块格式（命名元组）
DataChunk=namedtuple(
    'DataChunk',['data','timestamp','sample_count'] )

class DataBuffer:
    def __init__(self):
        self.max_size = CONFIG["buffer"]['max_size']
        self.overflow_policy = CONFIG["buffer"]['overflow_policy']

        self.queue = queue.Queue(maxsize=self.max_size)

        #统计计数器
        self._lock = threading.Lock()#创建一个线程锁对象
        self._total_put = 0  # 总放入数
        self._total_get = 0  # 总取出数
        self._total_discard = 0  # 总丢弃数
        self._total_get_latest_skip = 0  # get_latest 跳过的数据块数

    def put(self,data,timestamp=None,sample_count=None):

        '''放入一个数据块'''
        """
              放入一个数据块

              参数:
                  data: numpy数组，采样数据
                  timestamp: 时间戳（秒），如果为None则自动生成
                  sample_count: 全局采样点计数，如果为None则自动计算

              返回:
                  True: 成功放入
                  False: 数据被丢弃
        """
        if timestamp is None:
            timestamp = time.time()

        #创建数据块
        chunk = DataChunk(data=np.array(data),
                          timestamp=timestamp,
                          sample_count=sample_count if sample_count is not None else 0)

        with self._lock:#获取锁，如果锁被占用则等待，执行完语句后自动释放锁
            self._total_put += 1

        try:
            self.queue.put_nowait(chunk)#尝试放入数据，如果队列满了直接抛出异常
            return True

        except queue.Full:
            #队列满了，根据策略进行处理
            if self.overflow_policy == "discard_oldest":
                return self._discard_oldest(chunk)

            elif self.overflow_policy == "discard_newest":
                return self._discard_newest(chunk)

            elif self.overflow_policy == "block":
                return self._block_put(chunk)
            else:
                return self._discard_oldest(chunk)

    def _discard_oldest(self,new_chunk):
        '''丢弃最旧的数据块，放入新数据'''
        try:
            self.queue.get_nowait()
            with self._lock:
                self._total_discard += 1
                self._total_get += 1

            self.queue.put_nowait(new_chunk)
            return True
        except queue.Empty:
            return False

    def _discard_newest(self,new_chunk):
        '''丢弃新数据'''
        with self._lock:
            self._total_discard += 1
        return False

    def _block_put(self,new_chunk):
        '''阻塞直到有空位'''
        try:
            self.queue.put(new_chunk,timeout=1)#等待1秒
            with self._lock:
                self._total_get += 1
            return True
        except queue.Full:
            with self._lock:
                self._total_discard += 1
            return False

    def get(self,timeout=None):
        """
                取出一个数据块（阻塞方式）

                参数:
                    timeout: 超时时间（秒），None表示无限等待

                返回:
                    DataChunk: 数据块
                    None: 超时或队列空
        """
        try:
            chunk = self.queue.get(timeout=timeout)
            with self._lock:
                self._total_get += 1
            return chunk
        except queue.Empty:
            return None

    def get_nowait(self):#对原来有的进行封装
        """
        非阻塞取出一个数据块

        返回:
            DataChunk: 数据块
            None: 队列为空
        """
        try:
            chunk = self.queue.get_nowait()
            with self._lock:
                self._total_get += 1
            return chunk
        except queue.Empty:
            return None

    def get_latest(self):
        """
               获取最新的数据块，丢弃队列中所有其他数据

               适合显示跟不上采集速度时，直接跳到最新数据

               返回:
                   DataChunk: 最新的数据块
                   None: 队列为空
        """
        if self.queue.empty():
            return None

        #获取所有数据
        latest_chunk = None
        skipped = 0

        while not self.queue.empty():
            try:
                chunk = self.queue.get_nowait()

                # 只处理 DataChunk 对象，跳过其他类型
                if not isinstance(chunk, DataChunk):
                    print(f"警告: get_latest 跳过非 DataChunk: {type(chunk)}")
                    continue

                chunk = self.queue.get_nowait()
                # 确保返回的是整个 DataChunk 对象
                if latest_chunk is not None:
                    skipped += 1
                latest_chunk = chunk  # 保存整个 chunk，不是 chunk.data
            except queue.Empty:
                break

        #统计跳过的数据块数
        if skipped>0:
                with self._lock:
                    self._total_get_latest_skip += skipped

        #统计取出的总数
        if latest_chunk is not None:
                with self._lock:
                    self._total_get += (skipped + 1)

                if isinstance(latest_chunk, DataChunk):
                    return latest_chunk
                else:
                    print(f"错误: get_latest 返回了 {type(latest_chunk)} 而不是 DataChunk")
                    return None

        return None

    def get_all(self):
        """
                一次性取出队列中的所有数据块

                返回:
                    list[DataChunk]: 所有数据块的列表
        """
        chunks = []
        while not self.queue.empty():
            try:
                chunk = self.queue.get_nowait()
                chunks.append(chunk)
                with self._lock:
                    self._total_get += 1
            except queue.Empty:
                break

        return chunks

        return chunks

    def qsize(self):
        """当前队列中的数据块数量"""
        return self.queue.qsize()

    def is_empty(self):
        """队列是否为空"""
        return self.queue.empty()

    def is_full(self):
        """队列是否已满"""
        return self.queue.full()

    def clear(self):
        '''清空队列'''
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break
        with self._lock:
            self._total_get += 0#清空不计入取出统计

    def get_stats(self):
        """
               获取统计信息

               返回:
                   dict: 包含各种统计数据的字典
         """
        with self._lock:
            return {
                "total_put": self._total_put,
                "total_get": self._total_get,
                "total_discard": self._total_discard,
                "total_get_latest_skip": self._total_get_latest_skip,
                "current_size": self.queue.qsize(),
                "max_size": self.max_size,
                "usage_percent": (self.queue.qsize() / self.max_size * 100) if self.max_size > 0 else 0
            }

    def reset_stats(self):
        '''重置统计计数器'''
        with self._lock:
            self._total_get += 0
            self._total_discard += 0
            self._total_get_latest_skip += 0
            self._total_put += 0



