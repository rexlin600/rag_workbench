import { DatabaseOutlined } from '@ant-design/icons';
import { Card, Descriptions, Space, Table, Tag, Typography, message } from 'antd';
import React, { useEffect, useState } from 'react';
import { functionAPI } from '../../api';

const { Title, Text } = Typography;

const VectorCollectionManage = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [pagination, setPagination] = useState({
    current: 1,
    pageSize: 20,
    total: 0,
  });

  useEffect(() => {
    loadData(1, 20);
  }, []);

  const loadData = async (page, pageSize) => {
    setLoading(true);
    try {
      const res = await functionAPI.getVectorCollections(page, pageSize);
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
        message.error('加载向量集合列表失败');
      }
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载向量集合列表失败: ' + (error.message || '未知错误'));
    } finally {
      setLoading(false);
    }
  };

  const handleTableChange = (pagination) => {
    loadData(pagination.current, pagination.pageSize);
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

  const columns = [
    {
      title: '文件名',
      dataIndex: 'file_name',
      key: 'file_name',
      width: 300,
      render: (text) => (
        <Space>
          <DatabaseOutlined style={{ color: '#52c41a' }} />
          <span>{text}</span>
        </Space>
      ),
    },
    {
      title: '文件大小',
      dataIndex: 'file_size',
      key: 'file_size',
      width: 120,
      render: (size) => (
        <Tag color="green">{formatFileSize(size)}</Tag>
      ),
    },
    {
      title: '修改时间',
      dataIndex: 'modified_time',
      key: 'modified_time',
      width: 180,
      render: (text) => formatDate(text),
    },
    {
      title: '元数据',
      dataIndex: 'metadata',
      key: 'metadata',
      render: (metadata) => {
        if (!metadata || Object.keys(metadata).length === 0) {
          return <Tag color="default">无元数据</Tag>;
        }
        return (
          <Descriptions size="small" column={1} bordered>
            {Object.entries(metadata).map(([key, value]) => (
              <Descriptions.Item key={key} label={key}>
                {typeof value === 'object' ? JSON.stringify(value) : String(value)}
              </Descriptions.Item>
            ))}
          </Descriptions>
        );
      },
    },
  ];

  return (
    <div>
      <Title level={2}>
        <DatabaseOutlined /> 向量集合管理
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
        向量存储后，向量集合在这里展示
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
          scroll={{ x: 'max-content' }}
        />
      </Card>
    </div>
  );
};

export default VectorCollectionManage;
