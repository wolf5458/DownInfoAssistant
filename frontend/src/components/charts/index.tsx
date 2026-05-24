import { useEffect, useRef } from 'react';
import * as echarts from 'echarts';

// ═══════════════════════════════════════════════════
// 价格趋势图
// ═══════════════════════════════════════════════════

interface TrendChartProps {
  data: { date: string; price: number }[];
  height?: number;
}

export function TrendChart({ data, height = 300 }: TrendChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!chartRef.current) return;

    // 初始化图表
    if (!chartInstance.current) {
      chartInstance.current = echarts.init(chartRef.current);
    }

    // 图表配置
    const option: echarts.EChartsOption = {
      grid: {
        top: 20,
        right: 20,
        bottom: 40,
        left: 60,
      },
      xAxis: {
        type: 'category',
        data: data.map(d => d.date.slice(5)), // 只显示月-日
        axisLine: {
          lineStyle: { color: '#E5E1D8' }
        },
        axisLabel: {
          color: '#6B635B',
          fontSize: 11
        }
      },
      yAxis: {
        type: 'value',
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: {
          lineStyle: { color: '#E5E1D8', type: 'dashed' }
        },
        axisLabel: {
          color: '#6B635B',
          fontSize: 11,
          formatter: '¥{value}'
        }
      },
      series: [{
        type: 'line',
        data: data.map(d => d.price),
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: {
          color: '#1B4D3E',
          width: 2
        },
        itemStyle: {
          color: '#1B4D3E'
        },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(27, 77, 62, 0.2)' },
              { offset: 1, color: 'rgba(27, 77, 62, 0)' }
            ]
          }
        }
      }],
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1B4D3E',
        borderColor: '#1B4D3E',
        textStyle: { color: '#fff' },
        formatter: (params: any) => {
          const point = params[0];
          return `${point.name}<br/>价格: ¥${point.value}`;
        }
      }
    };

    chartInstance.current.setOption(option);

    // 响应式
    const handleResize = () => {
      chartInstance.current?.resize();
    };
    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
    };
  }, [data]);

  return (
    <div
      ref={chartRef}
      style={{ width: '100%', height: `${height}px` }}
    />
  );
}

// ═══════════════════════════════════════════════════
// 价格对比图
// ═══════════════════════════════════════════════════

interface CompareChartProps {
  data: {
    name: string;
    values: number[];
    dates: string[];
  }[];
  height?: number;
}

export function CompareChart({ data, height = 300 }: CompareChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!chartRef.current || !data.length) return;

    if (!chartInstance.current) {
      chartInstance.current = echarts.init(chartRef.current);
    }

    const colors = ['#1B4D3E', '#C8553D', '#2D6A4F', '#B5383B'];

    const option: echarts.EChartsOption = {
      grid: {
        top: 40,
        right: 20,
        bottom: 40,
        left: 60,
      },
      legend: {
        top: 0,
        textStyle: { color: '#3D3833' }
      },
      xAxis: {
        type: 'category',
        data: data[0]?.dates.map(d => d.slice(5)) || [],
        axisLine: { lineStyle: { color: '#E5E1D8' } },
        axisLabel: { color: '#6B635B', fontSize: 11 }
      },
      yAxis: {
        type: 'value',
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: '#E5E1D8', type: 'dashed' } },
        axisLabel: { color: '#6B635B', fontSize: 11, formatter: '¥{value}' }
      },
      series: data.map((item, index) => ({
        name: item.name,
        type: 'line',
        data: item.values,
        smooth: true,
        lineStyle: { color: colors[index % colors.length], width: 2 },
        itemStyle: { color: colors[index % colors.length] }
      })),
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1B4D3E',
        borderColor: '#1B4D3E',
        textStyle: { color: '#fff' }
      }
    };

    chartInstance.current.setOption(option);

    const handleResize = () => chartInstance.current?.resize();
    window.addEventListener('resize', handleResize);

    return () => window.removeEventListener('resize', handleResize);
  }, [data]);

  return <div ref={chartRef} style={{ width: '100%', height: `${height}px` }} />;
}
