import { FileTextOutlined, UploadOutlined } from '@ant-design/icons';
import {
    Alert,
    Button,
    Card,
    Col,
    Empty,
    message,
    Row,
    Select,
    Space,
    Tag,
    Typography,
    Upload
} from 'antd';
import React, { useEffect, useState } from 'react';
import { configAPI } from '../../api';

const { Title, Text } = Typography;
const { Option } = Select;

const DocumentParse = () => {
  const [file, setFile] = useState(null);
  const [fileInfo, setFileInfo] = useState(null);
  const [detectedType, setDetectedType] = useState(null);
  const [availableTools, setAvailableTools] = useState([]);
  const [selectedTool, setSelectedTool] = useState(null);
  const [parseModes, setParseModes] = useState([]);
  const [selectedMode, setSelectedMode] = useState(null);
  const [parsing, setParsing] = useState(false);
  const [parseResult, setParseResult] = useState(null);
  const [loadingConfig, setLoadingConfig] = useState(null);

  // 加载文档加载配置（用于识别文件类型）
  useEffect(() => {
    const loadLoadingConfig = async () => {
      try {
        const res = await configAPI.getLoadingConfig(true);
        setLoadingConfig(res.loading_config || {});
      } catch (error) {
        console.error('加载配置失败:', error);
      }
    };
    loadLoadingConfig();
  }, []);

  // 根据文件扩展名识别文档类型（从新的配置结构中识别）
  const detectFileType = (extension) => {
    if (!extension || !loadingConfig) return null;

    const ext = extension.toLowerCase().startsWith('.') 
      ? extension.toLowerCase() 
      : `.${extension.toLowerCase()}`;

    const loaders = loadingConfig.loaders || [];
    let matchedFileType = null;

    // 遍历所有加载器，查找支持该扩展名的文件类型
    for (const loaderConfig of loaders) {
      if (loaderConfig.enable === false) continue;

      for (const fileType of loaderConfig.supported_file_types || []) {
        if (fileType.enable === false) continue;
        
        const extensions = fileType.extensions || [];
        if (extensions.includes(ext)) {
          // 找到匹配的文件类型（只取第一个匹配的）
          if (!matchedFileType) {
            matchedFileType = {
              name: fileType.file_type,
              display_name: fileType.display_name,
              description: fileType.description,
              enabled: fileType.enable !== false,
            };
            break; // 找到第一个匹配的就退出
          }
        }
      }
      if (matchedFileType) break;
    }

    return matchedFileType;
  };

  // 根据文件类型获取可用的解析工具
  useEffect(() => {
    const loadParsingTools = async () => {
      if (!detectedType) {
        setAvailableTools([]);
        return;
      }

      try {
        const res = await configAPI.getParsingTools(detectedType.name, true);
        const tools = res.parsing_tools || [];
        const toolsForType = tools.find((t) => t.file_type === detectedType.name);
        
        if (toolsForType && toolsForType.tools) {
          const enabledTools = toolsForType.tools.filter(tool => tool.enable !== false);
          setAvailableTools(enabledTools);
          
          if (enabledTools.length === 1) {
            setSelectedTool(enabledTools[0].name);
          } else {
            setSelectedTool(null);
          }
        } else {
          setAvailableTools([]);
          setSelectedTool(null);
        }
      } catch (error) {
        console.error('加载解析工具失败:', error);
        message.error('加载解析工具配置失败');
        setAvailableTools([]);
      }
    };

    loadParsingTools();
  }, [detectedType]);

  // 解析模式中英文映射
  const parseModeMap = {
    'all_text': '全文解析',
    'by_pages': '按页面',
    'by_titles': '按标题',
    'by_sections': '按章节',
    'text_and_tables': '文本和表格分离',
    'structure_only': '仅结构',
  };

  // 当选择工具时，更新解析模式
  useEffect(() => {
    if (selectedTool && availableTools.length > 0) {
      const tool = availableTools.find((t) => t.name === selectedTool);
      if (tool) {
        // 使用 parsing_modes（新配置）或 supported_modes（兼容旧配置）
        const modes = tool.parsing_modes || tool.supported_modes || [];
        setParseModes(modes);
        if (modes.length === 1) {
          setSelectedMode(modes[0]);
        } else {
          setSelectedMode(null);
        }
      }
    } else {
      setParseModes([]);
      setSelectedMode(null);
    }
  }, [selectedTool, availableTools]);

  const handleFileChange = (info) => {
    const fileObj = info.file.originFileObj || info.file;
    
    if (!fileObj) {
      setFile(null);
      setFileInfo(null);
      setDetectedType(null);
      setAvailableTools([]);
      setSelectedTool(null);
      setSelectedMode(null);
      setParseResult(null);
      return;
    }

    const fileName = fileObj.name;
    const lastDotIndex = fileName.lastIndexOf('.');
    const extension = lastDotIndex >= 0 ? fileName.substring(lastDotIndex) : '';

    const detected = detectFileType(extension);

    setFile(fileObj);
    setFileInfo({
      name: fileName,
      size: fileObj.size,
      type: fileObj.type,
      extension: extension,
    });
    setDetectedType(detected);
    setSelectedTool(null);
    setSelectedMode(null);
    setParseResult(null);

    if (!detected) {
      message.warning(`无法识别文件类型: ${extension || '无扩展名'}`);
    } else if (!detected.enabled) {
      message.warning(`文档类型 "${detected.display_name}" 已被禁用`);
    }
  };

  const handleParse = async () => {
    if (!file || !detectedType || !selectedTool || !selectedMode) {
      message.warning('请完成所有必填项：文件、解析工具、解析模式');
      return;
    }

    if (!detectedType.enabled) {
      message.error('该文档类型已被禁用，无法解析');
      return;
    }

    setParsing(true);
    setParseResult(null);
    
    try {
      // TODO: 先上传文件
      // const uploadRes = await functionAPI.uploadFile(file);
      // if (!uploadRes.success) {
      //   throw new Error('文件上传失败');
      // }

      // TODO: 调用解析接口
      // const parseRes = await functionAPI.parseDocument({
      //   file_path: uploadRes.file_path,
      //   file_type: detectedType.name,
      //   tool_name: selectedTool,
      //   parse_mode: selectedMode,
      // });

      // 模拟解析结果（临时实现）
      await new Promise(resolve => setTimeout(resolve, 1500));
      
      const currentTime = new Date().toISOString();
      
      const mockResult = {
        success: true,
        data: {
          metadata: {
            filename: fileInfo.name,
            file_type: detectedType.name,
            parsing_tool: selectedTool,
            parse_mode: selectedMode,
            file_size: fileInfo.size,
            timestamp: currentTime,
          },
          content: [
            {
              type: 'text',
              content: '这是解析结果的预览内容。\n\n实际解析功能待实现。',
              page: 1,
            },
          ],
          raw_data: {
            message: '解析功能待实现，当前为预览模式',
          },
        },
      };

      setParseResult(mockResult.data);
      message.success('文档解析完成（预览模式）');
    } catch (error) {
      message.error(`解析失败: ${error.message}`);
    } finally {
      setParsing(false);
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  const selectedToolInfo = availableTools.find(t => t.name === selectedTool);

  return (
    <div>
      <Title level={2}>
        <FileTextOutlined /> 文档解析
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        只对文件进行解析，不做分块和存储～
      </Text>

      <Row gutter={[24, 24]}>
        {/* 左侧：配置区域 */}
        <Col xs={24} lg={10}>
          <Card 
            title="文件与配置" 
            style={{ height: '100%' }}
            headStyle={{ padding: '12px 20px' }}
            bodyStyle={{ padding: '16px 20px' }}
          >
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {/* 文件上传 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  上传文件
                </Text>
                <Upload
                  beforeUpload={() => false}
                  onChange={handleFileChange}
                  maxCount={1}
                  showUploadList={false}
                >
                  <Button icon={<UploadOutlined />} block size="middle">
                    选择文件
                  </Button>
                </Upload>
                {fileInfo && (
                  <div style={{ 
                    marginTop: 8,
                    padding: '8px 12px',
                    backgroundColor: '#f6ffed',
                    border: '1px solid #b7eb8f',
                    borderRadius: '6px',
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '6px',
                    alignItems: 'center',
                  }}>
                    <Tag color="green" style={{ margin: 0 }}>{fileInfo.name}</Tag>
                    <Tag color="blue" style={{ margin: 0 }}>{formatFileSize(fileInfo.size)}</Tag>
                    {fileInfo.extension && (
                      <Tag color="cyan" style={{ margin: 0 }}>{fileInfo.extension}</Tag>
                    )}
                    {detectedType && (
                      <Tag color={detectedType.enabled ? 'green' : 'red'} style={{ margin: 0 }}>
                        {detectedType.display_name}
                      </Tag>
                    )}
                    {detectedType && !detectedType.enabled && (
                      <Tag color="red" style={{ margin: 0 }}>已禁用</Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 解析工具选择 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  解析工具
                </Text>
                {!fileInfo || !detectedType || !detectedType.enabled ? (
                  <Select
                    style={{ width: '100%' }}
                    placeholder="请先上传文件"
                    disabled
                    size="middle"
                  />
                ) : availableTools.length > 0 ? (
                  <Select
                    style={{ width: '100%' }}
                    placeholder="请选择解析工具"
                    value={selectedTool}
                    onChange={setSelectedTool}
                    disabled={!fileInfo || !detectedType || !detectedType.enabled}
                    size="middle"
                  >
                    {availableTools.map((tool) => (
                      <Option key={tool.name} value={tool.name}>
                        <Space>
                          <Text strong>{tool.display_name}</Text>
                          <Text type="secondary" style={{ fontSize: 11 }}>
                            {tool.description}
                          </Text>
                        </Space>
                      </Option>
                    ))}
                  </Select>
                ) : (
                  <Alert
                    message="无可用的解析工具"
                    type="warning"
                    size="small"
                    showIcon
                    style={{ margin: 0 }}
                  />
                )}
                {selectedToolInfo && (
                  <div style={{ 
                    marginTop: 8,
                    padding: '8px 12px',
                    backgroundColor: '#fafafa',
                    borderRadius: '6px',
                    border: '1px solid #e8e8e8',
                  }}>
                    <Space direction="vertical" size="small" style={{ width: '100%' }}>
                      <div>
                        <Text type="secondary" style={{ fontSize: 11 }}>库: </Text>
                        <Tag color="purple" style={{ margin: 0, fontSize: '11px' }}>
                          {selectedToolInfo.library}
                        </Tag>
                      </div>
                      {selectedToolInfo.description && (
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {selectedToolInfo.description}
                        </Text>
                      )}
                    </Space>
                  </div>
                )}
              </div>

              {/* 解析模式和开始解析按钮 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  解析模式
                </Text>
                <Row gutter={8} align="middle">
                  <Col flex="auto">
                    {!selectedTool ? (
                      <Select
                        style={{ width: '100%' }}
                        placeholder="请先选择解析工具"
                        disabled
                        size="middle"
                      />
                    ) : parseModes.length > 0 ? (
                      <Select
                        style={{ width: '100%' }}
                        placeholder="请选择解析模式"
                        value={selectedMode}
                        onChange={setSelectedMode}
                        size="middle"
                        disabled={!selectedTool}
                      >
                        {parseModes.map((mode) => (
                          <Option key={mode} value={mode}>
                            {parseModeMap[mode] || mode}
                          </Option>
                        ))}
                      </Select>
                    ) : (
                      <Alert
                        message="该工具没有可用的解析模式"
                        type="warning"
                        size="small"
                        showIcon
                        style={{ margin: 0 }}
                      />
                    )}
                  </Col>
                  <Col flex="none">
                    <Button
                      type="primary"
                      size="middle"
                      onClick={handleParse}
                      loading={parsing}
                      disabled={!file || !detectedType || !detectedType.enabled || !selectedTool || !selectedMode}
                    >
                      {parsing ? '解析中...' : '开始解析'}
                    </Button>
                  </Col>
                </Row>
              </div>
            </Space>
          </Card>
        </Col>

        {/* 右侧：解析结果区域 */}
        <Col xs={24} lg={14}>
          <Card 
            title={
              <Space>
                <FileTextOutlined />
                <Text strong>解析结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {parseResult ? (
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                {/* 内容预览 */}
                <div>
                  <Text strong style={{ display: 'block', marginBottom: 12 }}>
                    内容预览
                    <Tag color="blue" style={{ marginLeft: 8 }}>
                      {parseResult.content?.length || 0} 个内容块
                    </Tag>
                  </Text>
                  {parseResult.content && parseResult.content.length > 0 ? (
                    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                      {parseResult.content.map((block, index) => (
                        <Card
                          key={index}
                          size="small"
                          title={
                            <Space>
                              <Tag color="blue">块 {index + 1}</Tag>
                              {block.type && <Tag>{block.type}</Tag>}
                              {block.page && <Tag color="purple">第 {block.page} 页</Tag>}
                            </Space>
                          }
                          style={{ backgroundColor: '#fafafa' }}
                        >
                          <div style={{ 
                            maxHeight: '500px', 
                            overflow: 'auto',
                            whiteSpace: 'pre-wrap',
                            wordBreak: 'break-word',
                            fontFamily: 'monospace',
                            fontSize: '13px',
                            lineHeight: '1.6',
                            padding: '8px',
                            backgroundColor: '#fff',
                            borderRadius: '4px',
                          }}>
                            {block.content || JSON.stringify(block, null, 2)}
                          </div>
                        </Card>
                      ))}
                    </Space>
                  ) : (
                    <Empty description="暂无解析内容" />
                  )}
                </div>

                {/* 缺省提示 */}
                <Alert
                  message="功能开发中"
                  description="文档解析和预览功能正在开发中，当前显示的是预览数据。实际解析功能待实现。"
                  type="info"
                  showIcon
                />
              </Space>
            ) : (
              <Empty 
                description={
                  <Space direction="vertical">
                    <Text type="secondary">暂无解析结果</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      请在上传文件并完成配置后点击"开始解析"
                    </Text>
                  </Space>
                }
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DocumentParse;
