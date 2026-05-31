

from datetime import datetime
from collections import deque
import datetime
import numpy as np
import time
from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation


plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

class RealtimeDisplay:
    def __init__(self,config,data_buffer):
        self.config = config
        self.data_buffer = data_buffer

        self.window_seconds=config["display"]["window_seconds"]#显示窗口
        self.refresh_rate=config["display"]["refresh_rate"]#刷新率
        self.y_range=config["display"]["y_range"]#y轴模式范围
        self.show_spectrum=config["display"]["show_spectrum"]#是否显示FFT频谱

        self.fs=config["acquisition"]["fs"]
        self.vref=config["acquisition"]["vref"]
        self.adc_bits=config["acquisition"]["adc_bits"]
        self.adc_max=2**self.adc_bits-1

        self.data_format=config["storage"].get("data_format","adc_code")

        self.window_samples=int(self.window_seconds*self.fs)#计算当前采集的采集点的个数，便于后期将多余的数据进行丢弃

        self.time_data=deque(maxlen=self.window_samples)#deque双端队列可以实现高效的删除和添加数据，添加新数据的时候会自动的删除最前面的数据
        #这里实现的是自动保存最近的点，删掉之前的点
        self.y_data=deque(maxlen=self.window_samples)#这个保存的是y轴的数据

        #状态标志
        self.is_running=False
        self.animation=None
        self.paused=False

        #计算刷新率的信息，fps可以实时显示当前的刷新频率，便于查找是否掉帧
        self.last_update=time.time()#这个表示返回从1970年1月1日到现在的秒数
        self.update_count=0#统计更新了多少次
        self.fps=0#存储计算出的刷新率

        # 计算显示窗口点数（用于显示）
        self.window_samples = int(self.window_seconds * self.fs)

        # 存储更多的数据点用于滚动（比如2-3倍窗口大小）
        self.storage_samples = int(self.window_seconds * self.fs * 3)  # 存储3倍数据
        self.time_data = deque(maxlen=self.storage_samples)
        self.y_data = deque(maxlen=self.storage_samples)

        self.setup_plot()

    #创建图形界面
    def setup_plot(self):
        self.fig,self.ax=plt.subplots(figsize=(12,6))#fig表示包含图形，ax表示包含坐标轴
        self.fig.canvas.manager.set_window_title('实时数据采集系统')

        #设置坐标轴标签
        self.ax.set_xlabel('时间（秒）')
        self.ax.set_ylabel('电压（v）')
        self.ax.set_title("实时时域波形")
        self.ax.grid(True,alpha=0.3)#是否显示直线

        #创建空曲线
        self.line=self.ax.plot([],[],'b-',linewidth=1)[0]#x轴和y轴都是空列表，画一条蓝色实线，线宽为1像素

        #设置x轴范围
        self.ax.set_xlim(0,self.window_seconds)#从0到显示的最大秒数

        #设置y轴范围
        if self.y_range=='auto':#这个是自动模式
            self.ax.set_ylim(0,self.adc_max)#表示显示从0到3.3v的全部信号当作y轴
        elif isinstance(self.y_range,list):#表示判断是不是列表，这个是手动模式
            self.ax.set_ylim(self.y_range[0],self.y_range[1])#表示根据用户设置的区间来进行显示

        #在图表上创建一个文本框
        self.stats_text=self.ax.text(0.02,0.98,'',
                                     transform=self.ax.transAxes,#使用相对坐标系
                                     verticalalignment='top',#垂直对齐
                                     fontsize=10,#字体大小
                                     bbox=dict(boxstyle="round",facecolor="wheat",alpha=0.5))#文本框样式圆角矩阵，小麦色背景，透明度为0.5

        #绑定键盘事件
        self.fig.canvas.mpl_connect('key_press_event',self._on_key_press)
        #self.fig是图表窗口，.canvas是画布，.mpl_connect绑定事件的方法

        plt.tight_layout()#这个是自动调整图表边距发和子图间距的方法

    def _on_key_press(self,event):
        if event.key == ' ':
            self.paused=not self.paused
            status='暂停'if self.paused else '恢复'
            print(f"显示{status}")

        elif event.key=='s':
            timestamp=datetime.now().strftime("%Y%m%d_%H%M%S")#datetime.now()表示获取当前的日期和时间，strftime把时间格式化成字符串
            filename=f'screenshot_{timestamp}.png'#生成文件名，并且将时间戳嵌进去
            self.fig.savefig(filename,dpi=150)#把当前图表窗口保存为图片，filenaem表示保存的文件名，dpi表示保存的图片的分辨率
            print(f'截图已保存{filename}')

    def _update_stats(self,y_data):
        '''更新统计信息（内部方法）'''
        if len(y_data)==0:
            return

        y_array = np.array(y_data)#将其转为numpy数组

        if self.data_format=="adc_code":#ADC模式
            mean_val=np.mean(y_array)
            std_val=np.std(y_array)
            min_val=np.min(y_array)
            max_val=np.max(y_array)
            voltage=mean_val*self.vref/(self.adc_max+1)#将ADC码换算成电压
            stats=f'均值：{mean_val:.1f}({voltage:.3f}V)|标准差：{std_val:.1f})'
            stats+= f'\n最小: {min_val:.0f} | 最大: {max_val:.0f}'

        else:#电压模式
            mean_val = np.mean(y_array)
            std_val = np.std(y_array)
            min_val = np.min(y_array)
            max_val = np.max(y_array)
            stats = f'均值: {mean_val:.3f}V | 标准差: {std_val:.3f}V'
            stats += f'\n最小: {min_val:.3f}V | 最大: {max_val:.3f}V'

        if self.fps>0:
            stats+=f'\n刷新率：{self.fps:.1f}fps'

        self.stats_text.set_text(stats)#把这个计算出来的fps显示在前面定义的文本框里面

    def _update_y_range(self):
        '''自适应y轴范围（内部方法）'''
        if self.y_range!="auto":#如果是手动调节就不需要这个自适应
            return

        if len(self.y_data)>0:
            y_array = np.array(self.y_data)
            y_min = np.min(y_array)
            y_max = np.max(y_array)

            margin=(y_max-y_min)*0.1#计算边框，让波形上下有空隙

            if self.data_format == "adc_code":
                margin = 10
            else:
                margin = 0.01

            self.ax.set_ylim(y_min-margin,y_max+margin)#设置的y轴的显示范围，下边界和上边界

    def update(self,frame):
        '''定时器回调：取数据、更新曲线'''
        print("DEBUG: update 被调用", frame)

        if self.paused:
            return self.line,

        chunk = self.data_buffer.get_latest()

        if chunk is None:
            return self.line,

        if isinstance(chunk, tuple) and len(chunk) == 2:
            # 格式: (data, timestamp)
            data_block = chunk[0]
            timestamp = chunk[1]
        elif hasattr(chunk, 'data') and hasattr(chunk, 'timestamp'):
            # 格式: DataChunk 对象
            data_block = chunk.data
            timestamp = chunk.timestamp
        elif isinstance(chunk, list) and len(chunk) == 2:
            # 格式: [data, timestamp]
            data_block = chunk[0]
            timestamp = chunk[1]
        else:
            print(f"未知数据格式: {type(chunk)}")
            return self.line,

        timestamp = chunk.timestamp
        n_samples = len(data_block)
        t = timestamp + np.arange(n_samples) / self.fs

        self.time_data.extend(t)
        self.y_data.extend(data_block)
        new_data_count = n_samples

        if new_data_count==0:#单个元素，后面的逗号表示这是元组
            return self.line,

        if len(self.y_data)>0:
            y_array=np.array(self.y_data)

            x_array = np.arange(len(y_array)) / self.fs
            #更新曲线数据

            print(f"数据点数: {len(y_array)}")
            print(f"current_max_time: {x_array[-1]:.2f}")
            print(f"window_seconds: {self.window_seconds}")

            self.line.set_data(x_array,y_array)#修改这条线的x和y数据

            #更新x轴的数据

            self.line.set_data(x_array, y_array)

            current_max_time = x_array[-1]  # 当前最大时间

            # 如果数据超过窗口大小，开始滚动
            if current_max_time > self.window_seconds:
                x_min = current_max_time - self.window_seconds
                x_max = current_max_time
            else:
                # 数据不足窗口大小时，从0开始
                x_min = 0
                x_max = self.window_seconds

            self.ax.set_xlim(x_min, x_max)


            #更新y轴范围
            self._update_y_range()

            #更新统计信息
            self._update_stats(y_array)

        #更新FPS统计（每经过1秒进行刷新）
        self.update_count+=1#这个函数会在一段时间内调用一次
        current_time=time.time()#这个表示返回从1970年1月1日到现在的秒数
        #fps就是计算在时间内
        if current_time-self.last_update>=1.0:
            self.fps=self.update_count/(current_time-self.last_update)#计算fps
            #初始化数值
            self.update_count=0
            self.last_update=current_time

        return self.line,

    def start(self):
        '''启动动画，显示窗口，进入主循环'''
        if self.is_running:
            print('显示已经在运行中')
            return

        self.is_running=True

        #计算刷新间隔（定时器间隔，每多少秒刷新一次）
        interval_ms=1000/self.refresh_rate#refresh_rate是刷新率

        # 添加初始化函数
        def init():
            self.line.set_data([], [])
            self.ax.set_xlim(0, self.window_seconds)
            if self.y_range == 'auto':
                if self.data_format == "adc_code":
                    self.ax.set_ylim(0, self.adc_max)
                else:
                    self.ax.set_ylim(0, self.vref)
            return self.line,

        self.animation=FuncAnimation(self.fig,#表示显示在哪个图表上面
                                     self.update,#定时调用哪个更新函数
                                     init_func=init,
                                     interval=interval_ms,#每多少秒调用一次
                                     blit=False,#是否用局部重绘优化（false表示每次进行全图重绘）
                                     repeat=True,
                                     cache_frame_data=False,)#是否缓存帧数据

        print(f"实时显示已启动 - 窗口: {self.window_seconds}秒, 刷新率: {self.refresh_rate}Hz")
        print("快捷键: 空格=暂停/恢复, S=截图")

        #显示窗口
        try:
            plt.show()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()#停止采集线程、释放硬件资源、保存数据等

    def stop(self):
        '''停止动画，关闭窗口'''
        self.is_running=False

        if self.animation is not None:
            try:
                self.animation.event_source.stop()#停止前面的animation
            except:
                pass
            self.animation = None#释放动画对象引用

        plt.close(self.fig)#关闭指定的窗口
        print('实时显示已停止')

    def set_csv_storage(self, csv_storage):
        """注入CSV存储对象"""
        self.csv_storage = csv_storage