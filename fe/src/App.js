import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { PieChart, Pie, Cell, ResponsiveContainer, Legend, Tooltip } from 'recharts';
import { Table, Pagination, ConfigProvider } from 'antd';
import styled from 'styled-components';
import 'antd/dist/antd.css';

const API_URL = process.env.REACT_APP_API_URL || '';
const AUTOTRADE_URL = process.env.REACT_APP_AUTOTRADE_URL || '';
const PENDING_API = 'http://45.251.114.164:5000/api/pending-list';

const formatNumber = (num) => {
  return new Intl.NumberFormat('vi-VN').format(num);
};


// Styled components for custom table styles
const CustomTable = styled(Table)`
  .ant-table-thead > tr > th {
    white-space: normal;
    height: auto;
    padding: 10px 8px;
  }

  .ant-table-tbody > tr > td {
    white-space: normal;
    height: auto;
    padding: 10px 8px;
  }

  .ant-table-thead > tr > th,
  .ant-table-tbody > tr > td {
    font-size: 0.875rem;
  }

  .ant-table-tbody > tr:hover > td {
    background-color: #f0f7ff;
  }
`;

const NotificationMessage = ({ message, type, onClose }) => {
  return (
    <div className={`fixed top-4 right-4 p-4 rounded-md shadow-md ${type === 'success' ? 'bg-green-500' : 'bg-red-500'} text-white`}>
      <p>{message}</p>
      <button onClick={onClose} className="absolute top-1 right-1 text-white">&times;</button>
    </div>
  );
};

const Sidebar = ({ activePage, setActivePage, loggedInPlatform }) => {
  return (
    <div className="bg-gray-800 text-white w-64 min-h-screen p-4">
      <h2 className="text-2xl font-bold mb-4 text-white">Auto Trading</h2>
      <ul>
        <li className={`mb-2 ${activePage === 'main' ? 'bg-gray-700' : ''}`}>
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => setActivePage('main')}
          >
            {loggedInPlatform === 'DNSE' ? 'DNSE Dashboard' : 'SSI Dashboard'}
          </button>
        </li>
        <li className={`mb-2 ${activePage === 'marketWave' ? 'bg-gray-700' : ''}`}>
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => setActivePage('marketWave')}
          >
            Sóng thị trường
          </button>
        </li>
        <li className={`mb-2 ${activePage === 'sectorWave' ? 'bg-gray-700' : ''}`}>
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => setActivePage('sectorWave')}
          >
            Sóng ngành
          </button>
        </li>
        <li className={`mb-2 ${activePage === 'stockInfo' ? 'bg-gray-700' : ''}`}>
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => setActivePage('stockInfo')}
          >
            Thông tin chứng khoán
          </button>
        </li>
        <li className={`mb-2 ${activePage === 'stockData' ? 'bg-gray-700' : ''}`}>
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => setActivePage('stockData')}
          >
            Chứng khoán realtime
          </button>
        </li>
        <li className="mb-2">
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => { window.location.href = '/fcdata'; }}   // mở qua BE
            title="Mở bảng FCData (Realtime/Lịch sử)"
          >
            Bảng FCData (Realtime/Lịch sử)
          </button>
        </li>
        <li className="mb-2">
          <button
            className="w-full text-left p-2 rounded"
            onClick={() => { window.location.href = AUTOTRADE_URL; }} // mở tới dịch vụ tự động
            title="Mở trang Giao dịch tự động"
          >
            Giao dịch tự động
          </button>
        </li>
      </ul>
    </div>
  );
};

const COLORS = ['#0AB67B', '#128B5F', '#FF9D00', '#E1442B'];
const MarketWaveChart = ({ data, title, updateTime }) => {
  const chartData = [
    { name: 'Chờ mua', value: data.waitbuy },
    { name: 'Mua', value: data.buy },
    { name: 'Chờ bán', value: data.waitsell },
    { name: 'Bán', value: data.sell }
  ];

  const renderCustomizedLabel = ({
    cx, cy, midAngle, innerRadius, outerRadius, percent, index, value
  }) => {
    const RADIAN = Math.PI / 180;
    const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
    const x = cx + radius * Math.cos(-midAngle * RADIAN);
    const y = cy + radius * Math.sin(-midAngle * RADIAN);

    if (value === 0) return null;

    return (
      <text
        x={x}
        y={y}
        fill="white"
        textAnchor="middle"
        dominantBaseline="central"
        fontSize="14"
        fontWeight="bold"
      >
        {value}
      </text>
    );
  };

  return (
    <div className="bg-white shadow-lg rounded-lg p-4 mb-4">
      <h3 className="text-lg font-semibold mb-2">{title}</h3>
      <p className="text-sm text-gray-500 mb-2">Cập nhật lúc: {updateTime}</p>
      <div className="h-64 relative">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={chartData}
              cx="50%"
              cy="50%"
              labelLine={false}
              label={renderCustomizedLabel}
              innerRadius={60}
              outerRadius={80}
              fill="#8884d8"
              dataKey="value"
            >
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2 flex items-center justify-center" style={{ width: '120px', height: '120px' }}>
          <div className="text-2xl font-bold">{data.total}</div>
        </div>
      </div>
    </div>
  );
};

const MarketWavePage = () => {
  const [todayWave, setTodayWave] = useState(null);
  const [historyWave, setHistoryWave] = useState([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);

  const fetchTodayWave = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/stock-wave-real`);
      setTodayWave(response.data);
    } catch (error) {
      console.error('Error fetching today wave data:', error);
    }
  };

  const fetchHistoryWave = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/stock-wave-history`);
      if (response.data && response.data.waveData && Array.isArray(response.data.waveData)) {
        const sortedWaveData = response.data.waveData.sort((a, b) => {
          return new Date(b.date) - new Date(a.date);
        });
        setHistoryWave(sortedWaveData);
      } else {
        console.error('Dữ liệu lịch sử sóng không hợp lệ:', response.data);
        setHistoryWave([]);
      }
    } catch (error) {
      console.error('Lỗi khi lấy dữ liệu lịch sử sóng:', error);
      setHistoryWave([]);
    }
  };

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      await Promise.all([fetchTodayWave(), fetchHistoryWave()]);
      setLoading(false);
    };

    fetchData();
    const interval = setInterval(fetchTodayWave, 60000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const handleScroll = () => {
      if (window.innerHeight + document.documentElement.scrollTop !== document.documentElement.offsetHeight) return;
      setPage(prevPage => prevPage + 1);
    };

    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  if (loading) {
    return (
      <div className="flex justify-center items-center h-screen">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-gray-900"></div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-8">
      <h2 className="text-2xl font-bold mb-4">Sóng thị trường</h2>
      {todayWave && (
        <MarketWaveChart
          data={todayWave}
          title="Sóng thị trường hôm nay"
          updateTime={new Date().toLocaleString()}
          isToday={true}
        />
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.isArray(historyWave) && historyWave.slice(0, page * 12).map((wave, index) => (
          <MarketWaveChart
            key={index}
            data={wave}
            title={`Dò sóng thị trường`}
            updateTime={wave.date}
            isToday={false}
          />
        ))}
      </div>
    </div>
  );
};

const SectorWavePage = () => {
  const [todayWave, setTodayWave] = useState([]);
  const [historyWave, setHistoryWave] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [updateTime, setUpdateTime] = useState('');

  const fetchTodayData = useCallback(async () => {
    try {
      const response = await axios.get(`${API_URL}/api/noti-branch`);
      const dataArray = Array.isArray(response.data) ? response.data : [response.data];
      setTodayWave(dataArray);
      setUpdateTime(new Date().toLocaleString());
    } catch (error) {
      console.error('Lỗi khi lấy dữ liệu sóng ngành hôm nay:', error);
      setTodayWave([]);
    }
  }, []);

  const fetchHistoryData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await axios.get(`${API_URL}/api/industry-wave`);
      setHistoryWave(response.data || []);
    } catch (error) {
      console.error('Lỗi khi lấy dữ liệu sóng ngành lịch sử:', error);
      setError('Không thể tải dữ liệu. Vui lòng thử lại sau.');
      setHistoryWave([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHistoryData();
    fetchTodayData();
    const interval = setInterval(fetchTodayData, 60000);
    return () => clearInterval(interval);
  }, [fetchHistoryData, fetchTodayData]);

  const getColorByFlag = (flag) => {
    switch (flag) {
      case 1: return '#0AB67B';
      case 2: return '#128B5F';
      case 3: return '#8ad300';
      case 4: return '#FF9D00';
      case 5: return '#E1442B';
      default: return 'transparent';
    }
  };

  const getContentByFlag = (flag) => {
    switch (flag) {
      case 1: return 'Dòng tiền đang tập trung vào';
      case 2: return 'Dòng tiền tiếp tục đổ vào';
      case 3: return 'Dòng tiền nhen nhóm tập trung vào';
      case 4: return 'Dòng tiền đang thoát ra';
      case 5: return 'Dòng tiền tiếp tục thoát ra';
      default: return '';
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center items-center h-screen">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-gray-900"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex justify-center items-center h-screen">
        <div className="text-red-500 text-xl">{error}</div>
      </div>
    );
  }

  const allIndustries = [...new Set([
    ...(Array.isArray(todayWave) ? todayWave.map(tw => tw.branch) : []),
    ...(Array.isArray(historyWave) ? historyWave.map(hw => hw.name) : [])
  ])];

  const allDates = historyWave.length > 0
    ? [...new Set(historyWave.flatMap(hw =>
      Array.isArray(hw.industryDatas)
        ? hw.industryDatas.map(data => data.date)
        : [hw.industryDatas?.date]
    ).filter(Boolean))]
      .sort((a, b) => new Date(b.split('/').reverse().join('-')) - new Date(a.split('/').reverse().join('-')))
    : [];

  const today = new Date().toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });

  return (
    <div className="container mx-auto px-2 py-4">
      <h2 className="text-xl font-bold mb-2">Sóng ngành</h2>
      <p className="text-xs text-gray-500 mb-2">Cập nhật lúc: {updateTime}</p>

      <div className="mb-4">
        <h3 className="text-sm font-semibold mb-1">Chú thích màu sắc:</h3>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
          {[2, 1, 3, 4, 5].map((flag) => (
            <div key={flag} className="flex items-center">
              <div className="w-4 h-4 rounded-full mr-1" style={{ backgroundColor: getColorByFlag(flag) }}></div>
              <span>{getContentByFlag(flag)}</span>
            </div>
          ))}
        </div>
      </div>

      {(todayWave.length === 0 && historyWave.length === 0) ? (
        <div className="text-center text-gray-500">Không có dữ liệu để hiển thị</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full bg-white text-xs">
            <thead>
              <tr>
                <th className="sticky left-0 z-10 bg-gray-100 px-2 py-1 text-left font-medium text-gray-500 uppercase tracking-wider">Ngành</th>
                <th className="px-2 py-1 text-left font-medium text-gray-500 uppercase tracking-wider bg-yellow-100">
                  Hôm nay ({today})
                </th>
                {allDates.map((date, index) => (
                  <th key={index} className="px-2 py-1 text-left font-medium text-gray-500 uppercase tracking-wider">
                    {date}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {allIndustries.map((industry, index) => (
                <tr key={index} className={index % 2 === 0 ? 'bg-gray-50' : 'bg-white'}>
                  <td className="sticky left-0 z-10 px-2 py-1 whitespace-nowrap font-medium text-gray-900 bg-white">
                    {industry}
                  </td>
                  <td className="px-2 py-1 whitespace-nowrap bg-yellow-100">
                    <div className="flex justify-center">
                      {Array.isArray(todayWave) && todayWave.find(tw => tw.branch === industry) && (
                        <div className="w-4 h-4 rounded-full" style={{ backgroundColor: getColorByFlag(todayWave.find(tw => tw.branch === industry).flag) }}></div>
                      )}
                    </div>
                  </td>
                  {allDates.map((date, dateIndex) => {
                    const historyData = historyWave.find(hw => hw.name === industry);
                    const dateData = Array.isArray(historyData?.industryDatas)
                      ? historyData?.industryDatas.find(data => data.date === date)
                      : historyData?.industryDatas?.date === date ? historyData.industryDatas : null;
                    return (
                      <td key={dateIndex} className="px-2 py-1 whitespace-nowrap">
                        <div className="flex justify-center">
                          {dateData && (
                            <div className="w-4 h-4 rounded-full" style={{ backgroundColor: getColorByFlag(dateData.flag) }}></div>
                          )}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

function StockInfoPage() {
  const [stockData, setStockData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);
  const [expandedDescriptions, setExpandedDescriptions] = useState({});
  const [total, setTotal] = useState(0);
  const [searchTerm, setSearchTerm] = useState('');
  const pageSize = 100;

  const fetchStockData = useCallback(async (page, search) => {
    try {
      setLoading(true);
      const response = await axios.get(`${API_URL}/api/all-stocks?page=${page}&pageSize=${pageSize}&search=${search}`);
      if (response.data && Array.isArray(response.data.stocks)) {
        const uniqueStocks = response.data.stocks.filter((stock, index, self) =>
          index === self.findIndex((t) => (
            t.ma_co_phieu === stock.ma_co_phieu
          ))
        );
        setStockData(uniqueStocks);
        setTotal(response.data.total);
        console.log('Dữ liệu nhận được từ API:', response.data);
      } else {
        console.error('Dữ liệu không hợp lệ:', response.data);
        setStockData([]);
        setTotal(0);
      }
    } catch (error) {
      console.error('Lỗi khi lấy dữ liệu cổ phiếu:', error);
      setStockData([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const delayDebounceFn = setTimeout(() => {
      fetchStockData(currentPage, searchTerm);
    }, 300);

    return () => clearTimeout(delayDebounceFn);
  }, [searchTerm, currentPage, fetchStockData]);

  const toggleDescription = (maCoPhieu) => {
    setExpandedDescriptions(prev => ({
      ...prev,
      [maCoPhieu]: !prev[maCoPhieu]
    }));
  };

  const formatNumber = (num) => {
    if (num === null || num === undefined) return 'N/A';

    if (typeof num === 'string') {
      num = num.replace(/[",]/g, '');
    }

    const parsedNum = parseFloat(num);
    if (isNaN(parsedNum)) return 'N/A';

    return parsedNum.toLocaleString('en-US', { maximumFractionDigits: 2 });
  };

  const columns = [
    {
      title: 'Mã CP',
      dataIndex: 'ma_co_phieu',
      key: 'ma_co_phieu',
      width: '10%',
      fixed: 'left',
      render: (text) => <span className="font-semibold text-blue-600">{text}</span>
    },
    {
      title: 'Tên công ty',
      dataIndex: 'ten_cong_ty',
      key: 'ten_cong_ty',
      width: '20%',
      render: (text) => <div className="whitespace-normal">{text}</div>,
    },
    {
      title: 'Thông tin',
      dataIndex: 'gioi_thieu',
      key: 'gioi_thieu',
      width: '30%',
      render: (text, record) => (
        <div>
          <div className="font-medium mb-1">Giới thiệu:</div>
          <div className="text-sm">{expandedDescriptions[record.ma_co_phieu] ? text : `${text?.slice(0, 100) || ''}...`}</div>
          {text && text.length > 100 && (
            <button
              className="text-blue-500 hover:text-blue-700 text-sm mt-1"
              onClick={() => toggleDescription(record.ma_co_phieu)}
            >
              {expandedDescriptions[record.ma_co_phieu] ? 'Thu gọn' : 'Xem thêm'}
            </button>
          )}
          <div className="font-medium mt-2 mb-1">Ngành nghề:</div>
          <div className="text-sm">{record.nganh_nghe}</div>
        </div>
      )
    },
    {
      title: 'Chỉ số tài chính',
      key: 'chi_so_tai_chinh',
      width: '20%',
      render: (_, record) => (
        <div>
          <div><span className="font-medium">EPS cơ bản:</span> {formatNumber(record.eps_co_ban)}</div>
          <div><span className="font-medium">EPS pha loãng:</span> {formatNumber(record.eps_pha_loang)}</div>
          <div><span className="font-medium">P/E:</span> {formatNumber(record.pe)}</div>
          <div><span className="font-medium">P/B:</span> {formatNumber(record.pb)}</div>
          <div><span className="font-medium">Giá trị sổ sách:</span> {formatNumber(record.gia_tri_so_sach)}</div>
        </div>
      )
    },
    {
      title: 'Thông tin giao dịch',
      key: 'thong_tin_giao_dich',
      width: '20%',
      render: (_, record) => (
        <div>
          <div><span className="font-medium">KLGD TB 10 phiên:</span> {formatNumber(record.klgd_tb_10_phien)}</div>
          <div><span className="font-medium">KL CP niêm yết:</span> {formatNumber(record.klcp_niem_yet)}</div>
          <div><span className="font-medium">KL CP lưu hành:</span> {formatNumber(record.klcp_luu_hanh)}</div>
          <div><span className="font-medium">Vốn hóa thị trường:</span> {formatNumber(record.von_hoa_thi_truong)}</div>
        </div>
      )
    },
    {
      title: 'Cơ cấu cổ đông',
      key: 'co_cau_co_dong',
      width: '20%',
      render: (_, record) => (
        <div>
          {record.co_cau_co_dong && record.co_cau_co_dong.map((item, index) => (
            <div key={index}>
              <span className="font-medium">{item.loai_co_dong}:</span> {formatNumber(item.ti_le_nam_giu)}%
            </div>
          ))}
        </div>
      )
    },
  ];

  const handlePageChange = (page) => {
    setCurrentPage(page);
  };

  const handleSearch = (e) => {
    setSearchTerm(e.target.value);
    setCurrentPage(1);
  };

  return (
    <div className="container mx-auto px-4 py-8">
      <h2 className="text-2xl font-bold mb-4 text-gray-800">Thông tin chứng khoán</h2>
      <div className="mb-4">
        <input
          type="text"
          placeholder="Tìm kiếm theo mã cổ phiếu hoặc tên công ty"
          className="w-full p-2 border border-gray-300 rounded-md shadow-sm focus:ring-indigo-500 focus:border-indigo-500"
          onChange={handleSearch}
          value={searchTerm}
        />
      </div>
      <div className="bg-white shadow-lg rounded-lg overflow-hidden">
        <CustomTable
          columns={columns}
          dataSource={stockData}
          loading={loading}
          rowKey={(record) => record.ma_co_phieu}
          pagination={false}
          scroll={{ y: 'calc(100vh - 300px)' }}
          className="custom-table"
        />
        <div className="p-4 border-t border-gray-200">
          <Pagination
            current={currentPage}
            total={total}
            pageSize={pageSize}
            onChange={handlePageChange}
            showSizeChanger={false}
            showQuickJumper
            showTotal={(total, range) => `${range[0]}-${range[1]} của ${total} mục`}
            className="text-center"
          />
        </div>
      </div>
    </div>
  );
}

const LoginModal = ({ isOpen, onClose, onLogin }) => {
  const [activeTab, setActiveTab] = useState('DNSE');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [consumerID, setConsumerID] = useState('');
  const [consumerSecret, setConsumerSecret] = useState('');
  const [twoFactorType, setTwoFactorType] = useState('OTP');
  const [code, setCode] = useState('');
  const [account, setAccount] = useState('');
  const [isSave, setIsSave] = useState(true);
  const [loginError, setLoginError] = useState('');
  const [loginStep, setLoginStep] = useState('credentials');

  const handleLogin = async () => {
    setLoginError('');
    if (activeTab === 'DNSE') {
      if (loginStep === 'credentials') {
        try {
          console.log('Sending login request to DNSE');
          const response = await axios.post(`${API_URL}/api/login`, { username, password });

          if (response.data.access_token) {
            setLoginStep('otp');
          } else {
            console.log('Login failed, no access token received');
            setLoginError('Đăng nhập thất bại. Vui lòng kiểm tra lại thông tin.');
          }
        } catch (error) {
          console.error('Error during DNSE login:', error.response ? error.response.data : error.message);
          setLoginError('Đăng nhập thất bại. Vui lòng thử lại sau.');
        }
      } else if (loginStep === 'otp') {
        try {
          const response = await axios.post(`${API_URL}/api/verify-otp`, { username, smart_otp: otp });

          if (response.data.access_token) {
            console.log('OTP verification successful, calling onLogin');
            onLogin('DNSE', {
              username,
              accessToken: response.data.access_token,
              tradingToken: response.data.trading_token
            });
            onClose();
          } else {
            console.log('OTP verification failed, no access token received');
            setLoginError('Xác thực OTP thất bại. Vui lòng thử lại.');
          }
        } catch (error) {
          console.error('Error during OTP verification:', error.response ? error.response.data : error.message);
          setLoginError('Xác thực OTP thất bại. Vui lòng thử lại sau.');
        }
      }
    } else {
      try {
        const response = await axios.post(`${API_URL}/api/ssi-access-token`, {
          consumerID,
          consumerSecret,
          twoFactorType,
          code,
          account,
          isSave
        });
        console.log('Kết quả trả về từ SSI:', response.data);
        if (response.data.data) {
          console.log('Các trường trong data:', Object.keys(response.data.data));
        }
        if (response.data.access_token) {
          onLogin('SSI', {
            accessToken: response.data.access_token,
            consumerID,
            consumerSecret,
            twoFactorType,
            account
          });
          onClose();
        } else {
          setLoginError('Lỗi khi lấy access token. Vui lòng kiểm tra lại thông tin.');
        }
      } catch (error) {
        console.error('Lỗi khi gọi API lấy access token:', error);
        setLoginError('Lỗi khi lấy access token. Vui lòng thử lại sau.');
      }
    }
  };

  const renderLoginForm = () => {
    if (activeTab === 'DNSE') {
      if (loginStep === 'credentials') {
        return (
          <>
            <input
              type="text"
              placeholder="Tên đăng nhập"
              className="w-full p-2 mb-4 border rounded"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <input
              type="password"
              placeholder="Mật khẩu"
              className="w-full p-2 mb-6 border rounded"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </>
        );
      } else if (loginStep === 'otp') {
        return (
          <input
            type="text"
            placeholder="Mã OTP"
            className="w-full p-2 mb-6 border rounded"
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
          />
        );
      }
    } else {
      return (
        <>
          <input
            type="text"
            placeholder="Consumer ID"
            className="w-full p-2 mb-4 border rounded"
            value={consumerID}
            onChange={(e) => setConsumerID(e.target.value)}
          />
          <input
            type="text"
            placeholder="Consumer Secret"
            className="w-full p-2 mb-4 border rounded"
            value={consumerSecret}
            onChange={(e) => setConsumerSecret(e.target.value)}
          />
          <input
            type="text"
            placeholder="Code OTP"
            className="w-full p-2 mb-4 border rounded"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <input
            type="text"
            placeholder="Số tài khoản"
            className="w-full p-2 mb-4 border rounded"
            value={account}
            onChange={(e) => setAccount(e.target.value)}
          />
          <select
            className="w-full p-2 mb-4 border rounded"
            value={twoFactorType}
            onChange={(e) => setTwoFactorType(e.target.value)}
          >
            <option value="PIN">PIN</option>
            <option value="OTP">OTP</option>
          </select>
          <div className="mb-4">
            <input
              type="checkbox"
              id="isSave"
              checked={isSave}
              onChange={(e) => setIsSave(e.target.checked)}
              className="mr-2"
            />
            <label htmlFor="isSave">Lưu thông tin đăng nhập</label>
          </div>
        </>
      );
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full flex items-center justify-center">
      <div className="bg-white p-8 rounded-lg shadow-xl w-full max-w-md">
        <h2 className="text-2xl font-bold mb-6 text-center">Đăng nhập vào tài khoản của bạn</h2>
        <div className="flex justify-center space-x-4 mb-6">
          <button
            className={`px-4 py-2 rounded-md ${activeTab === 'DNSE' ? 'bg-blue-500 text-white' : 'bg-gray-200 text-gray-800'}`}
            onClick={() => {
              setActiveTab('DNSE');
              setLoginStep('credentials');
            }}
          >
            DNSE
          </button>
          <button
            className={`px-4 py-2 rounded-md ${activeTab === 'SSI' ? 'bg-blue-500 text-white' : 'bg-gray-200 text-gray-800'}`}
            onClick={() => setActiveTab('SSI')}
          >
            SSI
          </button>
        </div>
        {renderLoginForm()}
        <button
          className="w-full bg-indigo-600 text-white p-2 rounded hover:bg-indigo-700"
          onClick={handleLogin}
        >
          {activeTab === 'DNSE' && loginStep === 'otp' ? 'Xác nhận OTP' : 'Đăng nhập'}
        </button>
        {loginError && (
          <p className="mt-4 text-red-500 text-center">{loginError}</p>
        )}
      </div>
    </div>
  );
};

const SSITradeHistoryTable = ({ tradeHistory, updateTime }) => {
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 100;

  const columns = [
    {
      title: 'Mã CP',
      dataIndex: 'instrumentID',
      key: 'instrumentID',
    },
    {
      title: 'Loại GD',
      dataIndex: 'buySell',
      key: 'buySell',
      render: (text) => (text === 'B' ? 'Mua' : 'Bán'),
    },
    {
      title: 'Khối lượng',
      dataIndex: 'quantity',
      key: 'quantity',
      render: (text) => formatNumber(text),
    },
    {
      title: 'Giá',
      dataIndex: 'matchedPrice',
      key: 'matchedPrice',
      render: (text) => `${formatNumber(text)} VND`,
    },
    {
      title: 'Thời gian',
      dataIndex: 'orderTime',
      key: 'orderTime',
      render: (text) => text || '—',
    },
    {
      title: 'Trạng thái',
      dataIndex: 'status',
      key: 'status',
    },
  ];

  const paginatedData = tradeHistory.slice(
    (currentPage - 1) * pageSize,
    currentPage * pageSize
  );

  return (
    <div className="overflow-x-auto">
      <div className="mb-4 text-sm text-gray-500">
        Cập nhật lúc: {updateTime}
      </div>
      <Table
        columns={columns}
        dataSource={paginatedData}
        pagination={false}
        rowKey={(record) => record.orderID}
        className="min-w-full"
      />
      <div className="mt-4 flex justify-center">
        <Pagination
          current={currentPage}
          total={tradeHistory.length}
          pageSize={pageSize}
          onChange={(page) => setCurrentPage(page)}
          showSizeChanger={false}
        />
      </div>
    </div>
  );
};

const StockDataPage = () => {
  const [stockData, setStockData] = useState({});
  const [lastUpdate, setLastUpdate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [activeExchange, setActiveExchange] = useState('HSX');

  const fetchStockData = useCallback(async () => {
    try {
      setLoading(true);
      const response = await axios.get(`${API_URL}/api/stock-data`);
      const newData = response.data.data;
      setStockData(prevData => {
        const updatedData = {};
        ['HSX', 'HNX', 'UPCOM'].forEach(exchange => {
          updatedData[exchange] = Object.values(newData).filter(stock => stock.Exchange === exchange).map(newStock => {
            const prevStock = prevData[exchange]?.find(s => s.Symbol === newStock.Symbol);
            return {
              ...newStock,
              isUpdated: prevStock && (
                newStock.LastPrice !== prevStock.LastPrice ||
                newStock.HighPrice !== prevStock.HighPrice ||
                newStock.LowPrice !== prevStock.LowPrice
              )
            };
          });
        });
        return updatedData;
      });
      setLastUpdate(response.data.last_update);
      setLoading(false);
    } catch (error) {
      console.error('Lỗi khi lấy dữ liệu chứng khoán:', error);
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStockData();
    const interval = setInterval(fetchStockData, 60000);
    return () => clearInterval(interval);
  }, [fetchStockData]);

  const renderStockTable = (exchange) => (
    <table className="min-w-full bg-white">
      <thead className="bg-gray-100">
        <tr>
          <th className="px-4 py-2 text-left">Mã CP</th>
          <th className="px-4 py-2 text-right">Giá mở cửa</th>
          <th className="px-4 py-2 text-right">Giá hiện tại</th>
          <th className="px-4 py-2 text-right">Giá cao nhất</th>
          <th className="px-4 py-2 text-right">Giá thấp nhất</th>
        </tr>
      </thead>
      <tbody>
        {stockData[exchange]?.map((stock, index) => (
          <tr key={stock.Symbol} className={index % 2 === 0 ? 'bg-gray-50' : 'bg-white'}>
            <td className="px-4 py-2 font-medium">{stock.Symbol}</td>
            <td className="px-4 py-2 text-right">{stock.OpenPrice}</td>
            <td className={`px-4 py-2 text-right ${stock.isUpdated ? 'bg-yellow-200' : ''}`}>
              {stock.LastPrice}
            </td>
            <td className={`px-4 py-2 text-right ${stock.isUpdated ? 'bg-yellow-200' : ''}`}>
              {stock.HighPrice}
            </td>
            <td className={`px-4 py-2 text-right ${stock.isUpdated ? 'bg-yellow-200' : ''}`}>
              {stock.LowPrice}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );

  return (
    <div className="container mx-auto px-4 py-8">
      <h2 className="text-2xl font-bold mb-4">Dữ liệu chứng khoán realtime</h2>
      <p className="text-sm text-gray-500 mb-4">
        Cập nhật lúc: {lastUpdate ? new Date(lastUpdate).toLocaleString() : 'N/A'}
      </p>
      <div className="mb-4">
        <button
          className={`px-4 py-2 mr-2 rounded ${activeExchange === 'HSX' ? 'bg-blue-500 text-white' : 'bg-gray-200'}`}
          onClick={() => setActiveExchange('HSX')}
        >
          HSX
        </button>
        <button
          className={`px-4 py-2 mr-2 rounded ${activeExchange === 'HNX' ? 'bg-blue-500 text-white' : 'bg-gray-200'}`}
          onClick={() => setActiveExchange('HNX')}
        >
          HNX
        </button>
        <button
          className={`px-4 py-2 rounded ${activeExchange === 'UPCOM' ? 'bg-blue-500 text-white' : 'bg-gray-200'}`}
          onClick={() => setActiveExchange('UPCOM')}
        >
          UPCOM
        </button>
      </div>
      {loading ? (
        <div className="flex justify-center items-center h-64">
          <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-gray-900"></div>
        </div>
      ) : (
        <div className="overflow-x-auto">
          {renderStockTable(activeExchange)}
        </div>
      )}
    </div>
  );
};

const App = () => {
  const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
  const [accountConfigOpen, setAccountConfigOpen] = useState(false);
  const [signals, setSignals] = useState([]);
  const [updateTime, setUpdateTime] = useState('');
  const [tradeDialogOpen, setTradeDialogOpen] = useState(false);
  const [selectedSignal, setSelectedSignal] = useState(null);
  const [username, setUsername] = useState('');
  const [accountInfo, setAccountInfo] = useState(null);
  const [selectedSubAccount, setSelectedSubAccount] = useState('');
  const [selectedLoanPackage, setSelectedLoanPackage] = useState('');
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [accountName, setAccountName] = useState('');
  const [loanPackages, setLoanPackages] = useState([]);
  const [notification, setNotification] = useState(null);
  const [activePage, setActivePage] = useState('main');
  const [loggedInPlatform, setLoggedInPlatform] = useState(null);
  const [ssiTradeHistory, setSSITradeHistory] = useState([]);
  const [ssiUpdateTime, setSSIUpdateTime] = useState('');
  const [accountLoading, setAccountLoading] = useState(false);
  const [accountError, setAccountError] = useState(null);

  const fetchAccountInfo = useCallback(async (accessToken) => {
    setAccountLoading(true);
    setAccountError(null);
    try {
      const response = await axios.get(`${API_URL}/api/account-info`, {
        headers: {
          'Authorization': `Bearer ${accessToken}`
        }
      });

      if (response.data) {
        setAccountInfo(response.data);
        setAccountName(response.data.name || '');
        setSelectedSubAccount(response.data.sub_accounts?.[0]?.id || '');
        setLoanPackages(response.data.loan_packages || []);
        setSelectedLoanPackage(response.data.loan_packages?.[0]?.id || '');
      } else {
        setAccountError('Dữ liệu tài khoản không đầy đủ');
        setAccountInfo(null);
      }
    } catch (error) {
      setAccountError(error.response?.data?.detail || error.message || "Lỗi không xác định");
      setAccountInfo(null);
      if (error.response?.status === 401) {
        setIsLoggedIn(false);
        localStorage.removeItem('access_token');
        setIsLoginModalOpen(true);
      }
    } finally {
      setAccountLoading(false);
    }
  }, []);

  const fetchSSITradeHistory = useCallback(async () => {
    if (isLoggedIn && loggedInPlatform === 'SSI') {
      try {
        const response = await axios.get(`${API_URL}/api/ssi-order-history`, {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('access_token')}`,
          },
        });
        setSSITradeHistory(response.data.order_histories || []);
        setSSIUpdateTime(new Date().toLocaleString());
      } catch (error) {
        console.error('Lỗi khi lấy lịch sử giao dịch SSI:', error);
      }
    }
  }, [isLoggedIn, loggedInPlatform]);

  useEffect(() => {
    fetchSSITradeHistory();
    const interval = setInterval(fetchSSITradeHistory, 60000); // Cập nhật mỗi phút
    return () => clearInterval(interval);
  }, [fetchSSITradeHistory]);

  useEffect(() => {
    const checkLoginStatus = async () => {
      const savedAccessToken = localStorage.getItem('access_token');
      if (savedAccessToken) {
        try {
          const response = await axios.post(`${API_URL}/api/check-token`, { access_token: savedAccessToken });
          if (response.data.valid) {
            setIsLoggedIn(true);
            setUsername(response.data.username);
            setLoggedInPlatform(response.data.platform);
            await fetchAccountInfo(savedAccessToken);
          } else {
            setIsLoggedIn(false);
            localStorage.removeItem('access_token');
            localStorage.removeItem('trading_token');
          }
        } catch (error) {
          console.error('Lỗi khi kiểm tra token:', error);
          setIsLoggedIn(false);
          localStorage.removeItem('access_token');
          localStorage.removeItem('trading_token');
        }
      } else {
        setIsLoggedIn(false);
      }
    };

    checkLoginStatus();
  }, [fetchAccountInfo]);

  useEffect(() => {
    const fetchData = async () => {
      if (isLoggedIn) {
        try {
          const accessToken = localStorage.getItem('access_token');
          if (accessToken) {
            await fetchAccountInfo(accessToken);
          }
          const signalsResponse = await axios.get(`${API_URL}/api/${loggedInPlatform === 'SSI' ? 'ssi-stocktraders-signals' : 'signals'}`);
          setSignals(signalsResponse.data.signals);
          setUpdateTime(signalsResponse.data.update_time);
        } catch (error) {
          console.error('Lỗi khi lấy dữ liệu:', error);
        }
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 60000); // Cập nhật mỗi phút
    return () => clearInterval(interval);
  }, [isLoggedIn, username, loggedInPlatform, fetchAccountInfo]);

  useEffect(() => {
    const fetchData = async () => {
      if (isLoggedIn) {
        try {
          const accessToken = localStorage.getItem('access_token');
          if (accessToken) {
            await fetchAccountInfo(accessToken);
          }
          const signalsResponse = await axios.get(`${API_URL}/api/${loggedInPlatform === 'SSI' ? 'ssi-stocktraders-signals' : 'signals'}`);
          setSignals(signalsResponse.data.signals);
          setUpdateTime(signalsResponse.data.update_time);
        } catch (error) {
          console.error('Lỗi khi lấy dữ liệu:', error);
        }
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 60000); // Cập nhật mỗi phút
    return () => clearInterval(interval);
  }, [isLoggedIn, username, loggedInPlatform, fetchAccountInfo]);

  const handleLoginClick = () => {
    setIsLoginModalOpen(true);
  };

  const handleLogin = async (platform, credentials) => {
    try {
      if (platform === 'DNSE') {
        localStorage.setItem('access_token', credentials.accessToken);
        localStorage.setItem('trading_token', credentials.tradingToken);
        setLoggedInPlatform('DNSE');
        setIsLoggedIn(true);
        setIsLoginModalOpen(false);
        await fetchAccountInfo(credentials.accessToken);
      } else if (platform === 'SSI') {
        const accessToken = credentials.accessToken;
        if (accessToken) {
          localStorage.setItem('access_token', accessToken);
          localStorage.setItem('ssi_consumer_id', credentials.consumerID);
          localStorage.setItem('ssi_consumer_secret', credentials.consumerSecret);
          localStorage.setItem('ssi_two_factor_type', credentials.twoFactorType);
          setLoggedInPlatform('SSI');
          setIsLoggedIn(true);
          setIsLoginModalOpen(false);
          await fetchAccountInfo(accessToken);
        } else {
          setNotification({ message: 'Access token không hợp lệ.', type: 'error' });
        }
      }
    } catch (error) {
      console.error('Lỗi khi đăng nhập:', error);
      setNotification({ message: 'Đăng nhập thất bại. Vui lòng thử lại.', type: 'error' });
    }
  };

  const handleTrade = async (signal) => {
    if (isLoggedIn) {
      try {
        setSelectedSignal(signal);
        setTradeDialogOpen(true);
      } catch (error) {
        console.error('Đặt lệnh thất bại:', error);
        let errorMessage = 'Đặt lệnh thất bại. Vui lòng thử lại sau.';
        if (error.response?.data?.code === 'CAN_NOT_PLACE_ORDER_ON_AOM_HALTED_SYMBOL') {
          errorMessage = 'Không thể đặt lệnh cho mã chứng khoán này do đang bị tạm ngừng giao dịch.';
        } else if (error.response?.data?.code === 'CAN_NOT_PLACE_ORDER_ON_THIS_SESSION') {
          errorMessage = 'Không thể đặt lệnh trong phiên giao dịch hiện tại.';
        }
        console.error(errorMessage);
      }
    }
  };

  const getPercentColor = (percent) => {
    const numPercent = parseFloat(percent);
    if (numPercent >= 75) return 'text-green-500';
    if (numPercent >= 50) return 'text-yellow-500';
    return 'text-red-500';
  };

  const getReliabilityColor = (reliability) => {
    const numReliability = parseFloat(reliability);
    if (numReliability >= 80) return 'text-green-500';
    if (numReliability >= 60) return 'text-yellow-500';
    return 'text-red-500';
  };

  const getPriceColor = (signal) => {
    if (signal.trade === 1) { // Mua
      return parseFloat(signal.realprice) <= parseFloat(signal.recommendedprice) ? 'text-green-500' : 'text-red-500';
    } else { // Bán
      return parseFloat(signal.realprice) >= parseFloat(signal.recommendedprice) ? 'text-green-500' : 'text-red-500';
    }
  };

  useEffect(() => {
    if (activePage === 'main' && isLoggedIn) {
      // Lấy accessToken hiện tại từ localStorage
      const accessToken = localStorage.getItem('access_token');
      if (accessToken) {
        fetchAccountInfo(accessToken);
      }
    }
    // eslint-disable-next-line
  }, [activePage, isLoggedIn]);

  useEffect(() => {
    const fetchAvailableCash = async () => {
      try {
        const res = await axios.get(`${API_URL}/api/ssi-cash-balance`, {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('access_token')}`,
          },
        });
        const availableCash = res.data?.availableCash || 0;
        console.log("💰 Số dư khả dụng:", availableCash);
      } catch (err) {
        console.error("Không lấy được số dư khả dụng:", err);
      }
    };

    fetchAvailableCash();
  }, []);

  const renderDashboard = () => {
    return (
    <div className="container mx-auto px-4 py-8">
      <header className="flex justify-between items-center mb-8">
        <h1 className="text-3xl font-bold text-gray-800">{loggedInPlatform} Dashboard</h1>
        <button
          className="bg-blue-500 hover:bg-blue-600 text-white font-semibold py-2 px-4 rounded-lg shadow-md transition duration-300 ease-in-out"
          onClick={handleLoginClick}
        >
          {isLoggedIn ? 'Đổi tài khoản' : 'Đăng nhập'}
        </button>
      </header>

      {isLoggedIn && accountInfo && (
        <div className="mb-8 space-y-4">
          {(() => {
            const ab = accountInfo.account_balance || {};
            const val = (v, suffix = '') =>
              (v === null || v === undefined || Number.isNaN(v))
                ? 'N/A'
                : `${formatNumber(v)}${suffix}`;

            return (
              <>
                {/* Thông tin tài khoản */}
                <div className="bg-white shadow-lg rounded-lg p-6">
                  <h2 className="text-2xl font-semibold mb-4 text-gray-700">Thông tin tài khoản</h2>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <p><span className="font-medium">Số tài khoản:</span> {accountInfo.custodyCode || 'N/A'}</p>
                      <p><span className="font-medium">Tên tài khoản:</span> {accountInfo.name || 'N/A'}</p>
                      <p><span className="font-medium">Số điện thoại:</span> {accountInfo.mobile || 'N/A'}</p>
                      <p><span className="font-medium">Email:</span> {accountInfo.email || 'N/A'}</p>
                    </div>
                    <div>
                      <p><span className="font-medium">Tổng tài sản:</span> {val(ab.totalAssets, ' VND')}</p>
                      <p><span className="font-medium">Giá trị CK (CIA):</span> {val(ab.cia, ' VND')}</p>
                      <p><span className="font-medium">Giá trị tài sản ròng (NAV):</span> {val(ab.netAssetValue, ' VND')}</p>
                      <p><span className="font-medium">Tổng nợ:</span> {val(ab.debt, ' VND')}</p>
                    </div>
                  </div>
                </div>

                {/* Số dư & sức mua */}
                <div className="bg-white shadow-lg rounded-lg p-6">
                  <h2 className="text-2xl font-semibold mb-4 text-gray-700">Số dư & Sức mua</h2>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <p><span className="font-medium">Số dư tiền (CashBal):</span> {val(ab.cashBal, ' VND')}</p>
                    <p><span className="font-medium">Sức mua (Purchasing Power):</span> {val(ab.purchasingPower, ' VND')}</p>
                    <p><span className="font-medium">Tiền khả dụng:</span> {val(ab.availableCash, ' VND')}</p>

                    <p><span className="font-medium">Tiền rút được:</span> {val(ab.withdrawableCash, ' VND')}</p>
                    <p><span className="font-medium">Tiền phong tỏa:</span> {val(ab.cashOnHold, ' VND')}</p>
                    <p><span className="font-medium">Tiền tạm giữ phí/thuế:</span> {val(ab.feeTaxOnHold, ' VND')}</p>
                  </div>
                </div>

                {/* Dòng tiền T+ & khớp lệnh trong ngày */}
                <div className="bg-white shadow-lg rounded-lg p-6">
                  <h2 className="text-2xl font-semibold mb-4 text-gray-700">Dòng tiền T+ & Khớp lệnh</h2>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <p><span className="font-medium">Tiền chờ về T+1:</span> {val(ab.receivingCashT1, ' VND')}</p>
                    <p><span className="font-medium">Tiền chờ về T+2:</span> {val(ab.receivingCashT2, ' VND')}</p>
                    <p><span className="font-medium">Tiền chờ về T+3:</span> {val(ab.receivingCashT3, ' VND')}</p>

                    <p><span className="font-medium">KL mua khớp hôm nay:</span> {val(ab.matchedBuyVolume)}</p>
                    <p><span className="font-medium">KL bán khớp hôm nay:</span> {val(ab.matchedSellVolume)}</p>
                    <p><span className="font-medium">Giá trị mua khớp:</span> {val(ab.matchedBuyValue, ' VND')}</p>
                  </div>
                </div>

                {/* Ký quỹ / Margin */}
                <div className="bg-white shadow-lg rounded-lg p-6">
                  <h2 className="text-2xl font-semibold mb-4 text-gray-700">Thông tin ký quỹ</h2>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <p><span className="font-medium">Dư nợ margin:</span> {val(ab.marginDebt ?? ab.loanBalance, ' VND')}</p>
                    <p><span className="font-medium">Hạn mức vay còn lại:</span> {val(ab.availableLoanLimit, ' VND')}</p>
                    <p><span className="font-medium">Tỷ lệ margin:</span> {ab.marginRatio != null ? `${ab.marginRatio}%` : 'N/A'}</p>

                    <p><span className="font-medium">Giá trị tài sản đảm bảo:</span> {val(ab.collateralValue, ' VND')}</p>
                    <p><span className="font-medium">Giá trị gọi ký quỹ (nếu có):</span> {val(ab.marginCallValue, ' VND')}</p>
                    <p><span className="font-medium">Ngưỡng call:</span> {ab.marginCallRatio != null ? `${ab.marginCallRatio}%` : 'N/A'}</p>
                  </div>
                </div>

                {/* P/L & khác */}
                <div className="bg-white shadow-lg rounded-lg p-6">
                  <h2 className="text-2xl font-semibold mb-4 text-gray-700">Lãi/Lỗ & Khác</h2>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <p><span className="font-medium">Lãi/Lỗ hôm nay:</span> {val(ab.profitLossToday, ' VND')}</p>
                    <p><span className="font-medium">Lãi/Lỗ lũy kế:</span> {val(ab.profitLossTotal, ' VND')}</p>
                    <p><span className="font-medium">Phí/Thuế hôm nay:</span> {val(ab.todayFeeTax, ' VND')}</p>

                    <p><span className="font-medium">Tiền cổ tức chờ về:</span> {val(ab.dividendReceivable, ' VND')}</p>
                    <p><span className="font-medium">Tiền bán chờ thanh toán:</span> {val(ab.proceedsPending, ' VND')}</p>
                    <p><span className="font-medium">Tiền đặt trước IPO/PO:</span> {val(ab.ipoDeposit, ' VND')}</p>
                  </div>
                </div>

                {/* Danh mục đầu tư */}
                {accountInfo.stock_position && accountInfo.stock_position.length > 0 && (
                  <div className="bg-white shadow-lg rounded-lg p-6">
                    <h2 className="text-2xl font-semibold mb-4 text-gray-700">Danh mục đầu tư</h2>
                    <div className="overflow-x-auto">
                      <table className="min-w-full">
                        <thead>
                          <tr className="bg-gray-100">
                            <th className="px-4 py-2 text-left">Mã CK</th>
                            <th className="px-4 py-2 text-right">Khối lượng</th>
                            <th className="px-4 py-2 text-right">Giá TB</th>
                            <th className="px-4 py-2 text-right">Giá hiện tại</th>
                            <th className="px-4 py-2 text-right">Giá trị</th>
                          </tr>
                        </thead>
                        <tbody>
                          {accountInfo.stock_position.map((stock, index) => (
                            <tr key={index} className={index % 2 === 0 ? 'bg-gray-50' : 'bg-white'}>
                              <td className="px-4 py-2">{stock.instrumentID}</td>
                              <td className="px-4 py-2 text-right">{val(stock.onHand)}</td>
                              <td className="px-4 py-2 text-right">{val(stock.avgPrice, ' VND')}</td>
                              <td className="px-4 py-2 text-right">{val(stock.marketPrice, ' VND')}</td>
                              <td className="px-4 py-2 text-right">{val((stock.onHand || 0) * (stock.marketPrice || 0), ' VND')}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </>
            );
          })()}
        </div>
      )}

      <main className="space-y-8">
        {isLoggedIn && (
          <>
            {/*<VirtualWalletCard />
            <TradingSignalAuto
              autotradeEnabled={autotradeEnabled}
              autotradeLoading={autotradeLoading}
              toggleAutotrade={toggleAutotrade}
            />*/}
            <div className="bg-white shadow-lg rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-6 py-4 border-b flex justify-between items-center">
                <h2 className="text-xl font-semibold text-gray-700">Trading Signals</h2>
                <p className="text-sm text-gray-500">
                  Update time: {updateTime}
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Mã CP</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Giao dịch</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Phần trăm</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Độ tin cậy</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Giá khuyến nghị</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Giá thực tế</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Thời gian</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Hành động</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {signals.map((signal, index) => (
                      <tr key={index} className="hover:bg-gray-50">
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{signal.ticker}</td>
                        <td className={`px-6 py-4 whitespace-nowrap text-sm font-medium ${signal.trade === 1 ? 'text-green-600' : 'text-red-600'}`}>
                          {signal.trade === 1 ? 'Mua' : 'Bán'}
                        </td>
                        <td className={`px-6 py-4 whitespace-nowrap text-sm ${getPercentColor(signal.percent)}`}>{signal.percent}%</td>
                        <td className={`px-6 py-4 whitespace-nowrap text-sm ${getReliabilityColor(signal.reliability)}`}>{signal.reliability || 'N/A'}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{signal.recommendedprice}</td>
                        <td className={`px-6 py-4 whitespace-nowrap text-sm ${getPriceColor(signal)}`}>{signal.realprice}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{signal.datetime}</td>
                        <td className="px-6 py-4 whitespace-nowrap">
                          <button
                            className={`${signal.trade === 1 ? 'bg-green-500 hover:bg-green-600' : 'bg-red-500 hover:bg-red-600'} text-white font-semibold py-1 px-3 rounded-full text-sm transition duration-300 ease-in-out`}
                            onClick={() => handleTrade(signal)}
                          >
                            {signal.trade === 1 ? 'Mua' : 'Bán'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-white shadow-lg rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-6 py-4 border-b">
                <h2 className="text-xl font-semibold text-gray-700">Lịch sử giao dịch</h2>
              </div>
              {loggedInPlatform === 'DNSE' ? (
                <TradeHistoryTable tradeHistory={accountInfo?.tradeHistory || []} updateTime={updateTime} />
              ) : (
                <SSITradeHistoryTable tradeHistory={ssiTradeHistory} updateTime={ssiUpdateTime} />
              )}
            </div>
          </>
        )}
      </main>
    </div>
    );
  };

  return (
    <ConfigProvider>
      <div className="flex min-h-screen bg-gray-100">
        <Sidebar activePage={activePage} setActivePage={setActivePage} loggedInPlatform={loggedInPlatform} />
        <div className="flex-1 overflow-x-hidden overflow-y-auto">
          {activePage === 'main' && renderDashboard()}
          {activePage === 'marketWave' && <MarketWavePage />}
          {activePage === 'sectorWave' && <SectorWavePage />}
          {activePage === 'stockInfo' && <StockInfoPage />}
          {activePage === 'stockData' && <StockDataPage />}
        </div>

        <LoginModal
          isOpen={isLoginModalOpen}
          onClose={() => setIsLoginModalOpen(false)}
          onLogin={handleLogin}
        />

        {tradeDialogOpen && accountInfo && (
          <TradeDialog
            onClose={() => setTradeDialogOpen(false)}
            signal={selectedSignal}
            username={username}
            accountInfo={accountInfo}
            subAccount={selectedSubAccount}
            loanPackage={selectedLoanPackage}
            setNotification={setNotification}
            platform={loggedInPlatform}
          />
        )}
        {notification && (
          <NotificationMessage
            message={notification.message}
            type={notification.type}
            onClose={() => setNotification(null)}
          />
        )}
      </div>
    </ConfigProvider>
  );
};

const TradeDialog = ({ onClose, signal, username, subAccount, loanPackage, setNotification, platform, accountInfo }) => {
  const [quantity, setQuantity] = useState(100);
  const [price, setPrice] = useState(0);
  const [orderType, setOrderType] = useState('LO');

  useEffect(() => {
    if (signal) {
      setPrice(parseFloat(signal.realprice));
    }
  }, [signal]);

  const handleQuantityChange = (e) => {
    const value = e.target.value;
    setQuantity(value === '' ? '' : parseInt(value, 10));
  };

  const handlePriceChange = (e) => {
    const value = e.target.value;
    setPrice(value === '' ? '' : parseFloat(value));
  };

  const generateRequestID = () => {
    return Math.floor(10000000 + Math.random() * 90000000).toString(); // Tạo ID 8 số ngẫu nhiên
  };

  const generateDeviceID = () => {
    let hex = [];
    for (let i = 0; i < 6; i++) {
      hex.push(
        Math.floor(Math.random() * 256)
          .toString(16)
          .padStart(2, '0')
          .toUpperCase()
      );
    }
    return hex.join(':'); // Vd: "AF:34:B7:89:5C:01"
  };

  const handleTrade = async () => {
    if (quantity === '' || price === '') {
      setNotification({ message: 'Vui lòng nhập số lượng và giá hợp lệ', type: 'error' });
      return;
    }

    try {
      const endpoint = platform === 'SSI' ? '/api/ssi-place-order' : '/api/trade';

      const dataDNSE = {
        symbol: signal.ticker,
        side: signal.trade === 1 ? 'NB' : 'NS',
        orderType,
        price,
        quantity,
        loanPackageId: loanPackage,
        accountNo: subAccount,
      }

      const accountNumber =
        accountInfo?.account_balance?.account ||
        accountInfo?.custodyCode ||
        accountInfo?.account ||
        '';

      if (!accountNumber) {
        setNotification({ message: 'Không tìm thấy số tài khoản để đặt lệnh.', type: 'error' });
        return;
      }
      const deviceId = generateDeviceID();
      const dataSSI = {
        instrumentID: signal.ticker, // Mã chứng khoán đặt lệnh
        market: "VN",  // Mã thị trường VN & VNFE
        buySell: signal.trade === 1 ? 'B' : 'S', // Loại lệnh Mua/Bán
        orderType: orderType, // Loại lệnh LO/ATO/ATC/MTL/MOK/MAK
        channelID: "WT", // Kênh đặt lệnh Nếu dùng API thì để WEB
        price: orderType === 'LO' ? price : 0, // Nếu orderType là LO thì price phải > 0, ngược lại = 0
        quantity: quantity, // Số lượng cổ phiếu đặt lệnh
        account: accountNumber, // fallback nếu thiếu
        requestID: generateRequestID(),
        deviceId: deviceId,// ID đặt lệnh trong ngày. Bắt buộc 8 số random
        // stopOrder: false,
        // stopPrice: 0,
        // stopType: "D",
        // stopStep: 0,
        // profitStep: 0,
        // deviceId: username, // ID thiết bị đặt lệnh
      }

      // {
      //   symbol: signal.ticker,
      //   buySell: signal.trade === 1 ? 'B' : 'S',
      //   quantity,
      //   price,
      //   subAccount,
      //   loanPackage,
      //   consumerID: localStorage.getItem('ssi_consumer_id'),
      //   consumerSecret: localStorage.getItem('ssi_consumer_secret'),
      //   twoFactorType: localStorage.getItem('ssi_two_factor_type'),
      // }

      const response = await axios.post(`${API_URL}${endpoint}`,
        platform === 'SSI' ? dataSSI : dataDNSE,
        {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('access_token')}`,
          },
        }
      );

      // console.log('Đặt lệnh thành công:', response.data);
      setNotification({ message: 'Đặt lệnh thành công!', type: 'success' });
      setTimeout(() => {
        onClose();
      }, 2000);

      return response.data;
    } catch (error) {
      console.error('Đặt lệnh thất bại:', error.response?.data?.detail);

      let errorMessage = 'Đặt lệnh thất bại. Vui lòng thử lại sau.';
      if (error.response?.data?.detail) {
      errorMessage = error.response.data.detail;
    }
      // Hiển thị thông báo lỗi cho người dùng
      setNotification({ message: errorMessage, type: 'error' });
    }
  };

  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full flex items-center justify-center">
      <div className="bg-white p-5 rounded-lg shadow-xl w-full max-w-md relative">
        <button
          className="absolute top-2 right-2 text-gray-500 hover:text-gray-700"
          onClick={onClose}
        >
          ✕
        </button>
        <h2 className="text-xl font-bold mb-4">Xác nhận giao dịch</h2>
        {signal && (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700">Số lượng</label>
              <input
                className="mt-1 w-full p-2 border rounded"
                type="number"
                value={quantity}
                onChange={handleQuantityChange}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Giá</label>
              <input
                className="mt-1 w-full p-2 border rounded"
                type="number"
                value={price}
                onChange={handlePriceChange}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Loại lệnh</label>
              <select
                className="mt-1 w-full p-2 border rounded"
                value={orderType}
                onChange={(e) => setOrderType(e.target.value)}
              >
                <option value="LO">LO</option>
                <option value="MP">MP</option>
                <option value="MTL">MTL</option>
                <option value="ATO">ATO</option>
                <option value="ATC">ATC</option>
                <option value="MOK">MOK</option>
                <option value="MAK">MAK</option>
              </select>
            </div>
            <button
              className={`w-full ${signal.trade === 1 ? 'bg-green-500 hover:bg-green-600' : 'bg-red-500 hover:bg-red-600'} text-white font-bold py-2 px-4 rounded`}
              onClick={handleTrade}
            >
              {signal.trade === 1 ? 'Mua' : 'Bán'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

const TradeHistoryTable = ({ tradeHistory, updateTime, platform }) => {
  return (
    <div className="overflow-x-auto">
      <div className="px-6 py-4 text-sm text-gray-500">
        Cập nhật lúc: {updateTime}
      </div>
      <table className="w-full">
        <thead className="bg-gray-50">
          <tr>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Mã CP</th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Loại GD</th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Khối lượng</th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Giá</th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Thời gian</th>
            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Trạng thái</th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {tradeHistory.length > 0 ? (
            tradeHistory.map((trade, index) => (
              <tr key={index}>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{trade.symbol || trade.instrumentID}</td>
                <td className={`px-6 py-4 whitespace-nowrap text-sm font-medium ${(trade.side === 'NB' || trade.buySell === 'B') ? 'text-green-600' : 'text-red-600'}`}>
                  {(trade.side === 'NB' || trade.buySell === 'B') ? 'Mua' : 'Bán'}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{trade.quantity.toLocaleString()}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{trade.price.toLocaleString()} VND</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                  {new Date(trade.createdDate || trade.inputTime).toLocaleString()}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">{trade.orderStatus}</td>
              </tr>
            ))
          ) : (
            <tr>
              <td colSpan="6" className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 text-center">
                Không có dữ liệu lịch sử giao dịch
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
};

export default App;
