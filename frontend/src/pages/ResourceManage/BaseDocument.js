import { DeleteOutlined, EyeOutlined, FileTextOutlined } from '@ant-design/icons';
import {
    Button,
    Card,
    Descriptions,
    Modal,
    Space,
    Table,
    Tag,
    Tooltip,
    Typography,
    message
} from 'antd';
import React, { useEffect, useState } from 'react';
import { functionAPI, loadAPI } from '../../api';

const { Title, Text } = Typography;

const LoadDocument = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [pagination, setPagination] = useState({
    current: 1,
    pageSize: 20,
    total: 0,
  });
  const [viewModalVisible, setViewModalVisible] = useState(false);
  const [viewingFile, setViewingFile] = useState(null);
  const [viewingData, setViewingData] = useState(null);

  useEffect(() => {
    loadData(1, 20);
  }, []);

  const loadData = async (page, pageSize) => {
    setLoading(true);
    try {
      const res = await functionAPI.getLoadedFiles(page, pageSize);
      if (res.success) {
        const files = (res.files || []).map((file) => ({
          ...file,
          key: file.file_name || file.file_path,
        }));
        setData(files);
        setPagination({
          current: res.pagination?.page || page,
          pageSize: res.pagination?.page_size || pageSize,
          total: res.pagination?.total || 0,
        });
      } else {
        message.error('加载文件列表失败');
      }
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载文件列表失败: ' + (error.message || '未知错误'));
    } finally {
      setLoading(false);
    }
  };

  const handleTableChange = (pagination) => {
    loadData(pagination.current, pagination.pageSize);
  };

  const handleView = async (record) => {
    try {
      setViewingFile(record.file_name);
      setViewingData(null);
      setViewModalVisible(true);
      
      const res = await loadAPI.getLoadedFile(record.file_name);
      if (res.success) {
        setViewingData(res.data);
      } else {
        message.error('获取文件内容失败');
        setViewModalVisible(false);
      }
    } catch (error) {
      console.error('查看文件失败:', error);
      message.error('查看文件失败: ' + (error.response?.data?.detail || error.message || '未知错误'));
      setViewModalVisible(false);
    }
  };

  const handleDelete = (record) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除文件 "${record.file_name}" 吗？此操作不可恢复。`,
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          const res = await loadAPI.deleteLoadedFile(record.file_name);
          if (res.success) {
            message.success('删除成功');
            // 重新加载当前页数据
            loadData(pagination.current, pagination.pageSize);
          } else {
            message.error('删除失败');
          }
        } catch (error) {
          console.error('删除文件失败:', error);
          message.error('删除失败: ' + (error.response?.data?.detail || error.message || '未知错误'));
        }
      },
    });
  };

  const formatFileSize = (bytes) => {
    if (!bytes) return '-';
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(2) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
  };

  const formatDate = (dateString) => {
    if (!dateString) return '-';
    try {
      const date = new Date(dateString);
      return date.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      });
    } catch {
      return dateString;
    }
  };

  const renderMetadata = (metadata) => {
    if (!metadata || Object.keys(metadata).length === 0) {
      return <Tag color="default">无元数据</Tag>;
    }
    
    // 提取需要显示的字段
    const metadataCount = Object.keys(metadata).length; // 元数据总数
    const loader = metadata.loader_name || metadata.loader_id || '-';
    const splitterId = metadata.splitter_id || '-';
    const totalChunks = metadata.total_chunks ?? '-';
    
    return (
      <Space size="small" direction="vertical" style={{ width: '100%', textAlign: 'left' }}>
        <div style={{ textAlign: 'left' }}>
          <Text type="secondary" style={{ fontSize: '12px' }}>元数据总数: </Text>
          <Tag color="blue">{metadataCount}</Tag>
        </div>
        <div style={{ textAlign: 'left' }}>
          <Text type="secondary" style={{ fontSize: '12px' }}>加载器: </Text>
          <Tag color="green">{loader}</Tag>
        </div>
        <div style={{ textAlign: 'left' }}>
          <Text type="secondary" style={{ fontSize: '12px' }}>切分策略: </Text>
          <Tag color="orange">{splitterId}</Tag>
        </div>
        <div style={{ textAlign: 'left' }}>
          <Text type="secondary" style={{ fontSize: '12px' }}>切片总数: </Text>
          <Tag color="purple">{totalChunks}</Tag>
        </div>
      </Space>
    );
  };

  const formatDuration = (seconds) => {
    if (!seconds && seconds !== 0) return '-';
    if (seconds < 1) {
      return `${(seconds * 1000).toFixed(0)} 毫秒`;
    } else if (seconds < 60) {
      return `${seconds.toFixed(2)} 秒`;
    } else {
      const minutes = Math.floor(seconds / 60);
      const remainingSeconds = (seconds % 60).toFixed(2);
      return `${minutes} 分 ${remainingSeconds} 秒`;
    }
  };

  const columns = [
    {
      title: '文件名',
      dataIndex: 'file_name',
      key: 'file_name',
      width: 300,
      align: 'left',
      ellipsis: {
        showTitle: false,
      },
      render: (text) => (
        <Tooltip placement="topLeft" title={text}>
          <Space>
            <FileTextOutlined style={{ color: '#1890ff' }} />
            <span>{text}</span>
          </Space>
        </Tooltip>
      ),
    },
    {
      title: '文件大小',
      dataIndex: 'file_size',
      key: 'file_size',
      width: 120,
      align: 'left',
      render: (size) => (
        <Tag color="blue">{formatFileSize(size)}</Tag>
      ),
    },
    {
      title: '元数据',
      dataIndex: 'metadata',
      key: 'metadata',
      width: 220,
      align: 'left',
      render: renderMetadata,
    },
    {
      title: '加载时间',
      dataIndex: 'metadata',
      key: 'load_duration',
      width: 120,
      align: 'left',
      render: (metadata) => {
        const duration = metadata?.load_duration;
        if (duration === undefined || duration === null) {
          return <Tag color="default">-</Tag>;
        }
        return <Tag color="cyan">{formatDuration(duration)}</Tag>;
      },
    },
    {
      title: '修改时间',
      dataIndex: 'modified_time',
      key: 'modified_time',
      width: 180,
      align: 'left',
      render: (text) => formatDate(text),
    },
    {
      title: '操作',
      key: 'action',
      width: 140,
      align: 'left',
      fixed: 'right',
      render: (_, record) => (
        <Space>
          <Button
            type="link"
            size="small"
            icon={<EyeOutlined />}
            onClick={() => handleView(record)}
          >
            查看
          </Button>
          <Button
            type="link"
            size="small"
            danger
            icon={<DeleteOutlined />}
            onClick={() => handleDelete(record)}
          >
            删除
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Title level={2}>
        <FileTextOutlined /> 加载文档管理
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
        文档加载后，加载的文档在这里展示
      </Text>
      <Card>
        <Table
          columns={columns}
          dataSource={data}
          loading={loading}
          pagination={{
            ...pagination,
            showSizeChanger: true,
            showQuickJumper: true,
            showTotal: (total) => `共 ${total} 条记录`,
            pageSizeOptions: ['10', '20', '50', '100'],
          }}
          onChange={handleTableChange}
          scroll={{ x: 1000 }}
        />
      </Card>

      {/* 查看文档详情模态框 */}
      <Modal
        title={
          <Space>
            <FileTextOutlined />
            <span>查看文档详情 - {viewingFile}</span>
          </Space>
        }
        open={viewModalVisible}
        onCancel={() => {
          setViewModalVisible(false);
          setViewingFile(null);
          setViewingData(null);
        }}
        footer={[
          <Button key="close" onClick={() => {
            setViewModalVisible(false);
            setViewingFile(null);
            setViewingData(null);
          }}>
            关闭
          </Button>,
        ]}
        width={800}
      >
        {viewingData ? (
          <div style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {/* 元数据 */}
            {viewingData.metadata && (
              <div style={{ marginBottom: 24 }}>
                <Typography.Title level={5}>元数据</Typography.Title>
                <Descriptions size="small" column={1} bordered>
                  {Object.entries(viewingData.metadata).map(([key, value]) => (
                    <Descriptions.Item key={key} label={key}>
                      {typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value)}
                    </Descriptions.Item>
                  ))}
                </Descriptions>
              </div>
            )}
            
            {/* 文档块 */}
            {viewingData.chunks && viewingData.chunks.length > 0 && (
              <div>
                <Typography.Title level={5}>
                  文档块 ({viewingData.chunks.length} 个)
                </Typography.Title>
                <Space direction="vertical" style={{ width: '100%' }} size="middle">
                  {viewingData.chunks.map((chunk, index) => (
                    <Card
                      key={index}
                      size="small"
                      title={`块 #${index + 1}`}
                      style={{ backgroundColor: '#fafafa' }}
                    >
                      <div style={{ 
                        whiteSpace: 'pre-wrap', 
                        wordBreak: 'break-word',
                        maxHeight: '200px',
                        overflow: 'auto'
                      }}>
                        {chunk.content || ''}
                      </div>
                      {chunk.metadata && Object.keys(chunk.metadata).length > 0 && (
                        <div style={{ marginTop: 12 }}>
                          <Descriptions size="small" column={2} bordered>
                            {Object.entries(chunk.metadata).map(([key, value]) => (
                              <Descriptions.Item key={key} label={key}>
                                {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                              </Descriptions.Item>
                            ))}
                          </Descriptions>
                        </div>
                      )}
                    </Card>
                  ))}
                </Space>
              </div>
            )}
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <Typography.Text type="secondary">加载中...</Typography.Text>
          </div>
        )}
      </Modal>
    </div>
  );
};

export default LoadDocument;
