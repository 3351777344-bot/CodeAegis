"""工具统一导出 —— 严格遵循 Handoff Contract 格式。

每一把工具导出为:
    { "name": {"func": callable, "schema": OpenAIFunctionSchema} }

第二棒组员可直接用此字典进行装饰器拦截或权限控制。
"""

from myagent.tools.file_tools import list_files, read_file
from myagent.tools.search_tools import search_text

tools: dict[str, dict] = {
    "list_files": {
        "func": list_files,
        "schema": {
            "name": "list_files",
            "description": "列出当前项目根目录下的所有文件和文件夹结构",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    "read_file": {
        "func": read_file,
        "schema": {
            "name": "read_file",
            "description": "读取指定相对路径文件的完整内容",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件相对路径（相对于项目根目录）",
                    },
                },
                "required": ["path"],
            },
        },
    },
    "search_text": {
        "func": search_text,
        "schema": {
            "name": "search_text",
            "description": "在项目中模糊搜索或关键字搜索包含特定文本的文件",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "搜索的关键字",
                    },
                },
                "required": ["keyword"],
            },
        },
    },
}
