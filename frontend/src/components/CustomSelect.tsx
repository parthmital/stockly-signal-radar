import * as Select from "@radix-ui/react-select";
import { Check, ChevronDown } from "lucide-react";

export interface SelectOption {
	value: string;
	label: string;
}

interface CustomSelectProps {
	id: string;
	label: string;
	value: string;
	options: SelectOption[];
	onChange: (value: string) => void;
}

export function CustomSelect({
	id,
	label,
	value,
	options,
	onChange,
}: CustomSelectProps) {
	return (
		<div className="field-group">
			<label className="field-label" htmlFor={id}>
				{label}
			</label>
			<Select.Root value={value} onValueChange={onChange}>
				<Select.Trigger id={id} className="select-trigger" aria-label={label}>
					<Select.Value />
					<Select.Icon aria-hidden="true">
						<ChevronDown size={15} />
					</Select.Icon>
				</Select.Trigger>
				<Select.Portal>
					<Select.Content
						className="select-content"
						position="popper"
						sideOffset={4}
					>
						<Select.Viewport>
							{options.map((option) => (
								<Select.Item
									key={option.value}
									value={option.value}
									className="select-item"
								>
									<Select.ItemText>{option.label}</Select.ItemText>
									<Select.ItemIndicator aria-hidden="true">
										<Check size={14} />
									</Select.ItemIndicator>
								</Select.Item>
							))}
						</Select.Viewport>
					</Select.Content>
				</Select.Portal>
			</Select.Root>
		</div>
	);
}
