import { DatabaseOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined, InfoCircleOutlined } from '@ant-design/icons';
import {
    Button,
    Card,
    Col,
    Descriptions,
    Modal,
    Pagination,
    Row,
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
  const [metadataModalVisible, setMetadataModalVisible] = useState(false);
  const [viewingMetadata, setViewingMetadata] = useState(null);
  const [chunkPage, setChunkPage] = useState(1);
  const chunkPageSize = 12;
  const [chunkMetadataModalVisible, setChunkMetadataModalVisible] = useState(false);
  const [viewingChunkMetadata, setViewingChunkMetadata] = useState(null);
  const [chunkInfoModalVisible, setChunkInfoModalVisible] = useState(false);
  const [viewingChunkInfo, setViewingChunkInfo] = useState(null);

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
      setChunkPage(1);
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

  const handleViewMetadata = (metadata) => {
    setViewingMetadata(metadata);
    setMetadataModalVisible(true);
  };

  const renderMetadata = (metadata, record) => {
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
        <div style={{ textAlign: 'left', marginTop: 4 }}>
          <Button
            type="link"
            size="small"
            icon={<EyeOutlined />}
            onClick={() => handleViewMetadata(metadata)}
            style={{ padding: 0, height: 'auto' }}
          >
            查看详情
          </Button>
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
      render: (metadata, record) => renderMetadata(metadata, record),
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
          setChunkPage(1);
        }}
        footer={[
          <Button key="close" onClick={() => {
            setViewModalVisible(false);
            setViewingFile(null);
            setViewingData(null);
            setChunkPage(1);
          }}>
            关闭
          </Button>,
        ]}
        width={1200}
      >
        {viewingData ? (
          <div style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {/* 文档块 - 表格形式渲染 */}
            {viewingData.chunks && viewingData.chunks.length > 0 && (
              <div>
                <Typography.Title level={5} style={{ marginBottom: 16 }}>
                  文档块 ({viewingData.chunks.length} 个)
                </Typography.Title>
                {/* 卡片网格布局 */}
                <Row gutter={[16, 16]}>
                  {viewingData.chunks
                    .slice((chunkPage - 1) * chunkPageSize, chunkPage * chunkPageSize)
                    .map((chunk, index) => {
                      const globalIndex = (chunkPage - 1) * chunkPageSize + index;
                      const fileId = chunk.metadata?.file_id || viewingData.metadata?.file_id || '';
                      const chunkIndex = chunk.metadata?.chunk_index ?? globalIndex;
                      const chunkId = chunk.metadata?.chunk_id || `${fileId}_${chunkIndex}`;
                      const sourceFileFull = chunk.metadata?.source || viewingData.metadata?.file_name || '';
                      const sourceFile = sourceFileFull.split('/').pop() || sourceFileFull.split('\\').pop() || sourceFileFull;
                      const wordCount = chunk.metadata?.word_count ?? chunk.content?.length ?? 0;
                      
                      return (
                        <Col xs={24} sm={12} lg={8} key={globalIndex}>
                          <Card
                            size="small"
                            style={{
                              height: '100%',
                              backgroundColor: '#fff',
                              border: '1px solid #e8e8e8',
                              borderRadius: '8px',
                              boxShadow: '0 2px 4px rgba(0,0,0,0.05)',
                            }}
                            bodyStyle={{ padding: '16px' }}
                          >
                            {/* 切片编号和ID */}
                            <div style={{ marginBottom: 12 }}>
                              <Space>
                                <Text strong style={{ fontSize: 16, color: '#1890ff' }}>
                                  #{globalIndex + 1}
                                </Text>
                                <Text type="secondary" style={{ fontSize: 12, fontFamily: 'monospace' }}>
                                  ID {chunkId}
                                </Text>
                              </Space>
                            </div>
                            
                            {/* 切片内容预览 */}
                            <div
                              style={{
                                minHeight: '120px',
                                maxHeight: '200px',
                                overflow: 'auto',
                                whiteSpace: 'pre-wrap',
                                wordBreak: 'break-word',
                                fontSize: '13px',
                                lineHeight: '1.6',
                                padding: '12px',
                                backgroundColor: '#fafafa',
                                borderRadius: '4px',
                                border: '1px solid #f0f0f0',
                                marginBottom: 12,
                              }}
                            >
                              {chunk.content || ''}
                            </div>
                            
                            {/* 底部元数据和操作按钮 */}
                            <div style={{
                              paddingTop: 12,
                              borderTop: '1px solid #f0f0f0',
                            }}>
                              <div style={{
                                display: 'flex',
                                justifyContent: 'space-between',
                                alignItems: 'center',
                                marginBottom: 8,
                              }}>
                                <Space size="small">
                                  <FileTextOutlined style={{ color: '#1890ff', fontSize: 14 }} />
                                  <Text style={{ fontSize: 12 }}>
                                    {sourceFile}
                                  </Text>
                                </Space>
                                <Text strong style={{ fontSize: 12, color: '#000' }}>
                                  字符 {wordCount}
                                </Text>
                              </div>
                              <div style={{
                                display: 'flex',
                                justifyContent: 'flex-end',
                                gap: 8,
                              }}>
                                <Button
                                  type="link"
                                  size="small"
                                  icon={<DatabaseOutlined />}
                                  onClick={() => {
                                    setViewingChunkMetadata(chunk.metadata || {});
                                    setChunkMetadataModalVisible(true);
                                  }}
                                  style={{ padding: '0 8px', fontSize: '12px' }}
                                >
                                  元数据
                                </Button>
                                <Button
                                  type="link"
                                  size="small"
                                  icon={<InfoCircleOutlined />}
                                  onClick={() => {
                                    setViewingChunkInfo(chunk);
                                    setChunkInfoModalVisible(true);
                                  }}
                                  style={{ padding: '0 8px', fontSize: '12px' }}
                                >
                                  详情
                                </Button>
                              </div>
                            </div>
                          </Card>
                        </Col>
                      );
                    })}
                </Row>
                
                {/* 分页控件 */}
                {viewingData.chunks.length > chunkPageSize && (
                  <div style={{ 
                    marginTop: 24, 
                    display: 'flex', 
                    justifyContent: 'space-between', 
                    alignItems: 'center' 
                  }}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      共 {viewingData.chunks.length} 个切片
                    </Text>
                    <Pagination
                      current={chunkPage}
                      pageSize={chunkPageSize}
                      total={viewingData.chunks.length}
                      onChange={(page) => setChunkPage(page)}
                      showSizeChanger={false}
                      showQuickJumper
                      showTotal={(total, range) => `第 ${range[0]}-${range[1]} 条，共 ${total} 条`}
                    />
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <Typography.Text type="secondary">加载中...</Typography.Text>
          </div>
        )}
      </Modal>

      {/* 查看元数据详情模态框 */}
      <Modal
        title={
          <Space>
            <EyeOutlined style={{ color: '#1890ff' }} />
            <span style={{ fontSize: '16px', fontWeight: 500 }}>元数据详情</span>
          </Space>
        }
        open={metadataModalVisible}
        onCancel={() => {
          setMetadataModalVisible(false);
          setViewingMetadata(null);
        }}
        footer={[
          <Button key="close" onClick={() => {
            setMetadataModalVisible(false);
            setViewingMetadata(null);
          }}>
            关闭
          </Button>,
        ]}
        width={800}
      >
        {viewingMetadata ? (
          <Descriptions 
            size="small" 
            column={2} 
            bordered
            labelStyle={{
              backgroundColor: '#fafafa',
              fontWeight: 500,
              color: '#595959',
              width: '140px',
              padding: '8px 12px',
              fontSize: '13px',
            }}
            contentStyle={{
              backgroundColor: '#ffffff',
              padding: '8px 12px',
              fontSize: '13px',
            }}
          >
            {Object.entries(viewingMetadata).map(([key, value]) => {
              // 根据字段名和值类型决定展示方式
              let valueComponent = null;
              
              if (typeof value === 'object' && value !== null) {
                const displayValue = JSON.stringify(value, null, 2);
                valueComponent = (
                  <pre style={{
                    margin: 0,
                    padding: '6px 10px',
                    backgroundColor: '#f5f5f5',
                    borderRadius: '3px',
                    border: '1px solid #e8e8e8',
                    fontSize: '12px',
                    fontFamily: 'Monaco, Consolas, "Courier New", monospace',
                    color: '#595959',
                    lineHeight: '1.5',
                    maxHeight: '120px',
                    overflow: 'auto',
                  }}>
                    {displayValue}
                  </pre>
                );
              } else {
                const stringValue = String(value);
                
                // 根据字段名使用不同的颜色和样式
                if (key.includes('id') || key.includes('ID')) {
                  valueComponent = (
                    <Tag color="blue" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('name') || key.includes('Name')) {
                  valueComponent = (
                    <Tag color="cyan" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('time') || key.includes('Time') || key.includes('timestamp')) {
                  valueComponent = (
                    <Tag color="purple" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('count') || key.includes('Count') || key.includes('total')) {
                  valueComponent = (
                    <Tag color="green" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('duration') || key.includes('Duration')) {
                  valueComponent = (
                    <Tag color="orange" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('file') || key.includes('File')) {
                  valueComponent = (
                    <Space size="small" style={{ margin: 0 }}>
                      <FileTextOutlined style={{ color: '#1890ff', fontSize: '14px' }} />
                      <Text style={{ fontSize: '13px', color: '#262626' }}>{stringValue}</Text>
                    </Space>
                  );
                } else if (key.includes('params') || key.includes('Params')) {
                  valueComponent = (
                    <pre style={{
                      margin: 0,
                      padding: '6px 10px',
                      backgroundColor: '#fffbe6',
                      borderRadius: '3px',
                      border: '1px solid #ffe58f',
                      fontSize: '12px',
                      fontFamily: 'Monaco, Consolas, "Courier New", monospace',
                      color: '#ad6800',
                      lineHeight: '1.5',
                      maxHeight: '100px',
                      overflow: 'auto',
                    }}>
                      {JSON.stringify(value, null, 2)}
                    </pre>
                  );
                } else {
                  valueComponent = (
                    <Text style={{ fontSize: '13px', color: '#262626' }}>{stringValue}</Text>
                  );
                }
              }
              
              return (
                <Descriptions.Item 
                  key={key} 
                  label={
                    <span style={{ 
                      display: 'flex', 
                      alignItems: 'center',
                      gap: '6px',
                    }}>
                      <span style={{
                        display: 'inline-block',
                        width: '3px',
                        height: '14px',
                        backgroundColor: '#1890ff',
                        borderRadius: '2px',
                        flexShrink: 0,
                      }} />
                      <span>{key}</span>
                    </span>
                  }
                >
                  {valueComponent || <Text style={{ fontSize: '13px' }}>{String(value)}</Text>}
                </Descriptions.Item>
              );
            })}
          </Descriptions>
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <Typography.Text type="secondary">无元数据</Typography.Text>
          </div>
        )}
      </Modal>

      {/* 查看文档块元数据模态框 */}
      <Modal
        title={
          <Space>
            <DatabaseOutlined style={{ color: '#1890ff' }} />
            <span style={{ fontSize: '16px', fontWeight: 500 }}>文档块元数据</span>
          </Space>
        }
        open={chunkMetadataModalVisible}
        onCancel={() => {
          setChunkMetadataModalVisible(false);
          setViewingChunkMetadata(null);
        }}
        footer={[
          <Button key="close" onClick={() => {
            setChunkMetadataModalVisible(false);
            setViewingChunkMetadata(null);
          }}>
            关闭
          </Button>,
        ]}
        width={800}
      >
        {viewingChunkMetadata ? (
          <Descriptions 
            size="small" 
            column={1} 
            bordered
            labelStyle={{
              backgroundColor: '#fafafa',
              fontWeight: 500,
              color: '#595959',
              padding: '8px 12px',
              fontSize: '13px',
              width: '150px',
            }}
            contentStyle={{
              backgroundColor: '#ffffff',
              padding: '8px 12px',
              fontSize: '13px',
              wordBreak: 'break-word',
              overflowWrap: 'break-word',
            }}
          >
            {Object.entries(viewingChunkMetadata).map(([key, value]) => {
              let valueComponent = null;
              
              if (typeof value === 'object' && value !== null) {
                const displayValue = JSON.stringify(value, null, 2);
                valueComponent = (
                  <pre style={{
                    margin: 0,
                    padding: '6px 10px',
                    backgroundColor: '#f5f5f5',
                    borderRadius: '3px',
                    border: '1px solid #e8e8e8',
                    fontSize: '12px',
                    fontFamily: 'Monaco, Consolas, "Courier New", monospace',
                    color: '#595959',
                    lineHeight: '1.5',
                    maxHeight: '120px',
                    overflow: 'auto',
                    wordBreak: 'break-word',
                    whiteSpace: 'pre-wrap',
                  }}>
                    {displayValue}
                  </pre>
                );
              } else {
                const stringValue = String(value);
                
                if (key.includes('id') || key.includes('ID')) {
                  // ID 类型使用代码样式，支持换行
                  valueComponent = (
                    <Text code style={{ 
                      fontSize: '12px',
                      backgroundColor: '#e6f7ff',
                      color: '#1890ff',
                      padding: '4px 8px',
                      borderRadius: '4px',
                      display: 'inline-block',
                      maxWidth: '100%',
                      wordBreak: 'break-all',
                      whiteSpace: 'normal',
                    }}>
                      {stringValue}
                    </Text>
                  );
                } else if (key.includes('count') || key.includes('Count') || key.includes('word_count')) {
                  valueComponent = (
                    <Tag color="green" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else if (key.includes('page')) {
                  valueComponent = (
                    <Tag color="purple" style={{ margin: 0, fontSize: '12px', padding: '2px 8px' }}>
                      {stringValue}
                    </Tag>
                  );
                } else {
                  // 普通文本，确保可以换行
                  valueComponent = (
                    <Text style={{ 
                      fontSize: '13px', 
                      color: '#262626',
                      wordBreak: 'break-word',
                      display: 'block',
                    }}>
                      {stringValue}
                    </Text>
                  );
                }
              }
              
              return (
                <Descriptions.Item 
                  key={key} 
                  label={
                    <span style={{ 
                      display: 'flex', 
                      alignItems: 'center',
                      gap: '6px',
                    }}>
                      <span style={{
                        display: 'inline-block',
                        width: '3px',
                        height: '14px',
                        backgroundColor: '#1890ff',
                        borderRadius: '2px',
                        flexShrink: 0,
                      }} />
                      <span>{key}</span>
                    </span>
                  }
                >
                  {valueComponent || <Text style={{ fontSize: '13px' }}>{String(value)}</Text>}
                </Descriptions.Item>
              );
            })}
          </Descriptions>
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <Typography.Text type="secondary">无元数据</Typography.Text>
          </div>
        )}
      </Modal>

      {/* 查看文档块信息模态框 */}
      <Modal
        title={
          <Space>
            <InfoCircleOutlined style={{ color: '#1890ff' }} />
            <span style={{ fontSize: '16px', fontWeight: 500 }}>文档块详情</span>
          </Space>
        }
        open={chunkInfoModalVisible}
        onCancel={() => {
          setChunkInfoModalVisible(false);
          setViewingChunkInfo(null);
        }}
        footer={[
          <Button key="close" onClick={() => {
            setChunkInfoModalVisible(false);
            setViewingChunkInfo(null);
          }}>
            关闭
          </Button>,
        ]}
        width={900}
      >
        {viewingChunkInfo ? (
          <div style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {/* 文档块基本信息 */}
            <Descriptions 
              size="small" 
              column={2} 
              bordered
              style={{ marginBottom: 16 }}
              labelStyle={{
                backgroundColor: '#fafafa',
                fontWeight: 500,
                color: '#595959',
                width: '140px',
                padding: '8px 12px',
                fontSize: '13px',
              }}
              contentStyle={{
                backgroundColor: '#ffffff',
                padding: '8px 12px',
                fontSize: '13px',
              }}
            >
              <Descriptions.Item label="块索引">
                <Tag color="blue">{viewingChunkInfo.metadata?.chunk_index ?? '-'}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="块ID">
                <Text code style={{ fontSize: '12px' }}>
                  {viewingChunkInfo.metadata?.chunk_id ?? '-'}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="文件ID">
                <Text code style={{ fontSize: '12px' }}>
                  {viewingChunkInfo.metadata?.file_id ?? '-'}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="字符数">
                <Tag color="green">
                  {viewingChunkInfo.metadata?.word_count ?? viewingChunkInfo.content?.length ?? 0}
                </Tag>
              </Descriptions.Item>
              {viewingChunkInfo.metadata?.page_number && (
                <Descriptions.Item label="页码">
                  <Tag color="purple">{viewingChunkInfo.metadata.page_number}</Tag>
                </Descriptions.Item>
              )}
              {viewingChunkInfo.metadata?.page_range && (
                <Descriptions.Item label="页码范围">
                  <Tag color="purple">{viewingChunkInfo.metadata.page_range}</Tag>
                </Descriptions.Item>
              )}
            </Descriptions>

            {/* 文档块内容 */}
            <div>
              <Typography.Title level={5} style={{ marginBottom: 12 }}>
                文档内容
              </Typography.Title>
              <div
                style={{
                  padding: '16px',
                  backgroundColor: '#fafafa',
                  borderRadius: '4px',
                  border: '1px solid #e8e8e8',
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                  fontSize: '14px',
                  lineHeight: '1.8',
                  maxHeight: '400px',
                  overflow: 'auto',
                }}
              >
                {viewingChunkInfo.content || ''}
              </div>
            </div>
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
