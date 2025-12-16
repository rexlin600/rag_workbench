import { ToolOutlined } from '@ant-design/icons';
import { Card, Collapse, Space, Switch, Table, Tag, Typography, message } from 'antd';
import React, { useEffect, useState } from 'react';
import { configAPI } from '../../api';

const { Title } = Typography;
const { Panel } = Collapse;

const ParsingToolConfig = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await configAPI.getParsingTools(null, true); // 包含已禁用的
      const tools = res.parsing_tools || [];
      
      // 转换为数据并排序
      const tableData = tools.map((fileTypeConfig) => {
        const toolList = (fileTypeConfig.tools || []).map((tool) => ({
          key: `${fileTypeConfig.file_type}-${tool.name}`,
          name: tool.name,
          display_name: tool.display_name,
          description: tool.description,
          library: tool.library,
          parsing_modes: tool.parsing_modes || tool.supported_modes || [], // 兼容新旧配置
          enable: tool.enable !== false,
        }));
        
        // 排序工具
        toolList.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
        
        return {
          key: fileTypeConfig.file_type,
          file_type: fileTypeConfig.file_type,
          tools: toolList,
          tools_count: toolList.length,
          enable: fileTypeConfig.enable !== false,
        };
      });
      
      // 排序：按文件类型
      tableData.sort((a, b) => a.file_type.localeCompare(b.file_type, 'zh-CN'));
      
      setData(tableData);
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleTool = async (fileType, toolName, enabled) => {
    try {
      const apiCall = enabled 
        ? configAPI.enableParsingTool 
        : configAPI.disableParsingTool;
      
      await apiCall({
        file_type: fileType,
        tool_name: toolName,
      });
      
      // 直接更新本地状态，不重新加载数据
      setData(prevData => 
        prevData.map(fileTypeConfig => {
          if (fileTypeConfig.file_type === fileType) {
            return {
              ...fileTypeConfig,
              tools: fileTypeConfig.tools.map(tool => 
                tool.name === toolName 
                  ? { ...tool, enable: enabled }
                  : tool
              ),
            };
          }
          return fileTypeConfig;
        })
      );
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message}`);
    }
  };

  const toolColumns = [
    {
      title: '工具名称',
      dataIndex: 'display_name',
      key: 'display_name',
      width: 180,
      sorter: (a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'),
      render: (text, record) => (
        <Space>
          <Tag color="green">{text}</Tag>
          <span style={{ color: '#999', fontSize: 12 }}>
            ({record.name})
          </span>
        </Space>
      ),
    },
    {
      title: '描述',
      dataIndex: 'description',
      key: 'description',
    },
    {
      title: '库名称',
      dataIndex: 'library',
      key: 'library',
      width: 150,
      sorter: (a, b) => a.library.localeCompare(b.library, 'zh-CN'),
      render: (text) => <Tag color="purple">{text}</Tag>,
    },
    {
      title: '支持的解析模式',
      dataIndex: 'parsing_modes',
      key: 'parsing_modes',
      render: (modes) => {
        // 解析模式中英文映射
        const parseModeMap = {
          'all_text': '全文解析',
          'by_pages': '按页面',
          'by_titles': '按标题',
          'by_sections': '按章节',
          'text_and_tables': '文本和表格分离',
          'structure_only': '仅结构',
        };
        return (
          <Space wrap>
            {modes?.map((mode, idx) => (
              <Tag key={idx} color="orange">
                {parseModeMap[mode] || mode}
              </Tag>
            ))}
          </Space>
        );
      },
    },
    {
      title: '状态',
      dataIndex: 'enable',
      key: 'enable',
      width: 100,
      render: (enable) => (
        <Tag color={enable ? 'success' : 'default'}>
          {enable ? '已启用' : '已禁用'}
        </Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      render: (_, record, fileType) => (
        <Switch
          checked={record.enable}
          onChange={(checked) => handleToggleTool(fileType, record.name, checked)}
          checkedChildren="启用"
          unCheckedChildren="禁用"
        />
      ),
    },
  ];

  return (
    <div>
      <Title level={2}>
        <ToolOutlined /> 文档解析配置
      </Title>
      <Card loading={loading}>
        <Collapse
          defaultActiveKey={[]}
          expandIconPosition="start"
        >
          {data.map((fileTypeConfig) => (
            <Panel
              key={fileTypeConfig.key}
              header={
                <Space>
                  <Tag color="blue" style={{ fontSize: 14, margin: 0 }}>
                    {fileTypeConfig.file_type}
                  </Tag>
                  <Tag color="purple">{fileTypeConfig.tools_count} 个工具</Tag>
                  <Tag color={fileTypeConfig.enable ? 'success' : 'default'}>
                    {fileTypeConfig.enable ? '已启用' : '已禁用'}
                  </Tag>
                </Space>
              }
            >
              <Table
                columns={toolColumns.map(col => {
                  if (col.key === 'action') {
                    return {
                      ...col,
                      render: (_, record) => (
                        <Switch
                          checked={record.enable}
                          onChange={(checked) => handleToggleTool(fileTypeConfig.file_type, record.name, checked)}
                          checkedChildren="启用"
                          unCheckedChildren="禁用"
                        />
                      ),
                    };
                  }
                  return col;
                })}
                dataSource={fileTypeConfig.tools}
                pagination={false}
                size="small"
                rowKey="key"
              />
            </Panel>
          ))}
        </Collapse>
      </Card>
    </div>
  );
};

export default ParsingToolConfig;
